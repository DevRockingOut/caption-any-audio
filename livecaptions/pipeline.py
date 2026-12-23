"""Turns captured sound into live and finished captions."""

import queue
import threading
import time

import numpy as np

from . import text
from .audio import FRAME, RATE, Booster, PhraseSplitter, Resampler

STALLED = 0.3  # seconds without sound before it counts as silence


class Pipeline(threading.Thread):
    """Reads `source.blocks` until stopped, then finishes the last phrase.

    These are called from this thread:
    on_text(words, is_final)
    on_phrase(words, start, end): a finished phrase, and the time.monotonic() moments
        between which it was spoken.
    on_delay(seconds): how long ago the newest sound in the live text was played.
    on_error(message): the pipeline has ended.
    """

    def __init__(self, source, detector, transcriber, on_text, on_phrase, on_delay, on_error):
        super().__init__(daemon=True)
        self._source = source
        self._transcriber = transcriber
        self._splitter = PhraseSplitter(detector)
        self._resampler = Resampler(source.sample_rate)
        self._booster = Booster()
        self._on_text, self._on_phrase = on_text, on_phrase
        self._on_delay, self._on_error = on_delay, on_error
        self._left_over = np.zeros(0, np.float32)
        self._last_sound = self._heard_until = time.monotonic()
        self._stopping = threading.Event()

    def stop(self):
        self._stopping.set()

    def run(self):
        try:
            while not self._stopping.is_set():
                self._step()
            while not self._source.blocks.empty():
                self._step()
            if self._splitter.speaking:
                self._finish(self._splitter.end(), self._heard_until)
        except Exception as error:
            self._on_error(f"{type(error).__name__}: {error}")
        finally:
            self._transcriber.discard()

    def _step(self):
        try:
            captured_at, samples = self._source.blocks.get(timeout=0.1)
        except queue.Empty:
            self._fill_silence()
            return
        self._last_sound = captured_at
        self._hear(self._resampler.process(samples), captured_at)

    def _fill_silence(self):
        """Windows sends nothing while the computer is silent, but phrases must still end."""
        now = time.monotonic()
        gap = now - self._last_sound
        if self._splitter.speaking and gap >= STALLED:
            self._last_sound = now
            self._hear(np.zeros(int(gap * RATE), np.float32), now)

    def _hear(self, samples, captured_at):
        data = np.concatenate((self._left_over, samples))
        whole = len(data) // FRAME * FRAME
        self._left_over = data[whole:]
        new_audio = []
        for start in range(0, whole, FRAME):
            self._heard_until = captured_at - (len(data) - start - FRAME) / RATE
            updates = self._splitter.feed(self._booster(data[start:start + FRAME]))
            for index, update in enumerate(updates):
                if update.finished is not None:
                    new_audio = []
                    # A phrase that was cut ends before the sound that now starts the next one.
                    later = sum(len(u.new_audio) for u in updates[index + 1:])
                    self._finish(update, self._heard_until - later / RATE)
                else:
                    new_audio.append(update.new_audio)
        if new_audio:
            self._show_live(np.concatenate(new_audio), captured_at)

    def _show_live(self, audio, captured_at):
        result = self._transcriber.add(audio)
        if result:
            words, waiting = result
            self._on_text(text.unfinished(words, self._transcriber.language), False)
            self._on_delay(time.monotonic() - captured_at + waiting)

    def _finish(self, phrase, ended_at):
        words = text.finished(self._transcriber.finish(phrase.finished), self._transcriber.language)
        self._on_phrase(words, ended_at - len(phrase.finished) / RATE + phrase.quiet_before,
                        ended_at - phrase.quiet_after)
        self._on_text(words, True)
