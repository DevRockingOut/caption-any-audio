"""The speech detector and the speech-to-text model. Both run on this computer."""

import time

import numpy as np
import transcribe_cpp

from .audio import RATE
from .models import MODELS
from .text import share_found
from .whisper import Whisper, is_small_talk

DETECTOR_MODEL = "silero-vad-v6.2-F32.gguf"

# Seconds of new sound between two readings of the live text.
SPEEDS = {"accurate": 1.0, "faster": 0.5}


class SpeechDetector:
    """Gives the probability, 0 to 1, that a 512-sample frame is speech.

    It misses voices that are sung, auto-tuned or under loud music. With
    `music` on, every audible frame counts as speech and the speech-to-text
    model decides whether there are words in it.
    """

    AUDIBLE = 0.02  # peak level, after boosting

    def __init__(self):
        self._model = transcribe_cpp.Model(MODELS / DETECTOR_MODEL)
        self._session = self._model.vad_session()
        self.music = False

    def __call__(self, frame):
        speech = self._session.stream_feed(frame).probs[0]
        if not self.music:
            return speech
        # Still higher for clear speech, so long phrases are cut between words.
        return 0.5 + speech / 2 if np.abs(frame).max() > self.AUDIBLE else 0.0

    def reset(self):
        self._session.stream_reset()


class Transcriber:
    """Writes live text while someone speaks, then reads the whole phrase once more.

    Call add() with sound as it arrives and finish() with the complete phrase.

    Whisper has no live mode, so the live text comes from reading the phrase so
    far again and again. Each reading knows more of the phrase than the one
    before, so it replaces it, unless it lost many of the words.

    Under loud music Whisper can write whole sentences that nobody said, but
    different ones each time. With `music` on, only words that two readings in a
    row agree on are used.

    `speed` is a key of SPEEDS.
    """

    BREATHER = 1.5  # wait at least this many times as long as the last reading took

    def __init__(self):
        self._whisper = Whisper()
        self.device = self._whisper.device
        self.music = False
        self.speed = "accurate"
        self.language = None
        self._took = 0.0  # seconds that the last reading for live text lasted
        self.discard()
        self._warm_up()
        self._took = 0.0

    def _warm_up(self):
        """The first use is slow, so do it before any captions are needed."""
        noise = np.random.default_rng(0).normal(0, 0.01, 8 * RATE).astype(np.float32)
        self.add(noise)
        self.finish(noise)
        self._whisper.heard = None  # it may have heard words in the noise

    def add(self, audio):
        """Return (text so far, seconds of sound still waiting), or None if unchanged."""
        self._heard.append(audio)
        self._unread += len(audio) / RATE
        # On a busy graphics card, reading less often keeps the captions from falling behind.
        if self._unread < max(SPEEDS[self.speed], self.BREATHER * self._took):
            return None
        self._unread = 0.0
        started = time.monotonic()
        words = self._whisper.read(np.concatenate(self._heard), self.language, self._whisper.heard,
                                   quick=True)
        self._took = time.monotonic() - started
        self._live = self._better(words)
        return self._live, 0.0

    def finish(self, audio):
        """Return the final text of the phrase."""
        words = self._better(self._whisper.read(audio, self.language, self._whisper.heard))
        self.discard()
        return words

    def _better(self, words):
        """Choose between a new reading and the live text there is."""
        last, self._last = self._last, words
        if self.music and (is_small_talk(words) or share_found(last, words) < 0.5):
            return self._live
        missed = not words or (len(self._live) > 40 and len(words) < len(self._live) / 2)
        return self._live if missed else words

    def discard(self):
        self._heard = []  # the phrase so far
        self._unread = 0.0  # seconds since the last reading
        self._live = ""
        self._last = ""  # the last reading, used or not
