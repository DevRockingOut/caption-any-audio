"""Resampling, boosting and splitting live audio into phrases."""

from dataclasses import dataclass

import numpy as np

RATE = 16_000
FRAME = 512  # 32 ms, the window size Silero expects at 16 kHz


class Resampler:
    """Convert a stream of mono blocks to 16 kHz without clicks between blocks."""

    def __init__(self, source_rate):
        self._step = source_rate / RATE
        self._passthrough = source_rate == RATE
        if self._passthrough:
            return
        taps = 2 * int(16 * max(self._step, 1)) + 1
        cutoff = 0.46 * min(1.0, 1 / self._step)
        n = np.arange(taps) - taps // 2
        kernel = np.sinc(2 * cutoff * n) * np.hamming(taps)
        self._kernel = kernel / kernel.sum()
        self._history = np.zeros(taps - 1)
        self._last = 0.0
        self._position = 1.0  # next output, counted from self._last

    def process(self, block):
        if self._passthrough or not len(block):
            return block.astype(np.float32)
        joined = np.concatenate((self._history, block))
        self._history = joined[-len(self._history):]
        filtered = np.convolve(joined, self._kernel, "valid")
        samples = np.concatenate(([self._last], filtered))
        self._last = filtered[-1]
        count = max(0, int(np.floor((len(filtered) - self._position) / self._step)) + 1)
        positions = self._position + self._step * np.arange(count)
        self._position += self._step * count - len(filtered)
        return np.interp(positions, np.arange(len(samples)), samples).astype(np.float32)


class Booster:
    """Raises quiet sound to a normal level, one frame at a time.

    The gain follows the recent peak level. It drops at once when the sound gets
    louder, so nothing is distorted, and rises gradually. Near-silence never
    changes it.
    """

    TARGET = 0.5
    MOST = 100.0  # 40 dB
    SILENCE = 0.0005  # peak level, about -66 dB
    RISE = 10 ** (8 / 20 * FRAME / RATE)  # 8 dB per second

    def __init__(self):
        self._level = 0.0
        self.gain = 1.0

    def __call__(self, frame):
        peak = float(np.abs(frame).max())
        if peak > self.SILENCE:
            self._level = max(peak, self._level / self.RISE)
        before = self.gain
        if self._level:
            self.gain = min(max(self.TARGET / self._level, 1.0), self.MOST)
        if self.gain > before:
            return frame * np.linspace(before, self.gain, len(frame), dtype=np.float32)
        return frame * np.float32(self.gain)


@dataclass
class Update:
    """What one frame did to the current phrase."""

    new_audio: np.ndarray | None = None  # sound to add to the live captions
    finished: np.ndarray | None = None  # the whole phrase, once it has ended
    # Seconds in `finished` before the first word and after the last one.
    quiet_before: float = 0.0
    quiet_after: float = 0.0


class PhraseSplitter:
    """Finds phrases: speech that ends at a pause.

    `speech_probability` takes one 512-sample frame and returns 0..1.
    """

    START, STOP = 0.5, 0.35

    def __init__(self, speech_probability, pause=0.6, short_pause=0.3, long_phrase=8.0,
                 longest=15.0, lead_in=0.5, shortest=0.1):
        def frames(seconds):
            return round(seconds * RATE / FRAME)

        self._probability = speech_probability
        self._pause = frames(pause)
        self._short_pause = frames(short_pause)  # enough once a phrase is long
        self._long_phrase = frames(long_phrase)
        self._longest = frames(longest)
        self._shortest = frames(shortest)  # briefer sounds are not speech
        self._lead_in = frames(lead_in)
        self._frames = []
        self._scores = []
        self._run = 0  # frames of speech in a row, or of quiet once speaking
        self._quiet_before = 0.0
        self.speaking = False

    def feed(self, frame):
        """Add one frame and return the updates it caused, in order."""
        score = self._probability(frame)
        self._frames.append(frame)
        self._scores.append(score)
        if not self.speaking:
            self._run = self._run + 1 if score >= self.START else 0
            if self._run < self._shortest:
                del self._frames[:-self._lead_in]
                del self._scores[:-self._lead_in]
                return []
            self.speaking = True
            self._quiet_before = (len(self._frames) - self._run) * FRAME / RATE
            self._run = 0
            return [Update(new_audio=np.concatenate(self._frames))]
        self._run = self._run + 1 if score < self.STOP else 0
        long = len(self._frames) >= self._long_phrase
        if self._run >= (self._short_pause if long else self._pause):
            return [self.end()]
        if len(self._frames) >= self._longest:
            return self._cut()
        return [Update(new_audio=frame)]

    def _cut(self):
        """Nobody paused: split at the least speech-like moment near the end."""
        recent = self._scores[-self._longest // 3:]
        keep = len(self._scores) - len(recent) + int(np.argmin(recent)) + 1
        updates = [Update(finished=np.concatenate(self._frames[:keep]),
                          quiet_before=self._quiet_before)]
        self._quiet_before = 0.0
        del self._frames[:keep]
        del self._scores[:keep]
        self._run = 0
        if self._frames:
            updates.append(Update(new_audio=np.concatenate(self._frames)))
        return updates

    def end(self):
        """End the phrase now and return the update that finishes it."""
        update = Update(finished=np.concatenate(self._frames), quiet_before=self._quiet_before,
                        quiet_after=self._run * FRAME / RATE)
        self._frames, self._scores = [], []
        self._run = 0
        self.speaking = False
        return update
