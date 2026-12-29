"""The speech detector and the speech-to-text model. Both run on this computer."""

import time

import numpy as np
import transcribe_cpp

from .audio import RATE
from .cohere import Cohere, SmallCohere
from .models import MODELS
from .qwen import Qwen
from .text import SteadyText

DETECTOR_MODEL = "silero-vad-v6.2-F32.gguf"

# The speech-to-text models to choose from. Each has read(audio, language) and a device.
ENGINES = {"accurate": Qwen, "balanced": Cohere, "light": SmallCohere}

# Seconds of new sound between two readings of the live text.
SPEEDS = {"accurate": 0.5, "faster": 0.25}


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

    The model has no live mode, so the live text comes from reading the phrase so
    far again and again. The newest words of a reading are often wrong and the
    punctuation keeps changing, so SteadyText shows only what two readings agree on.

    `engine` is a key of ENGINES and `speed` one of SPEEDS.
    """

    BREATHER = 1.5  # wait at least this many times as long as the last reading took

    def __init__(self, engine="accurate"):
        self.engine = engine
        self._model = ENGINES[engine]()
        self.device = self._model.device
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

    def add(self, audio):
        """Return (text so far, seconds of sound still waiting), or None if unchanged."""
        self._heard.append(audio)
        self._unread += len(audio) / RATE
        # On a busy graphics card, reading less often keeps the captions from falling behind.
        if self._unread < max(SPEEDS[self.speed], self.BREATHER * self._took):
            return None
        self._unread = 0.0
        started = time.monotonic()
        self._live.update(self._model.read(np.concatenate(self._heard), self.language))
        self._took = time.monotonic() - started
        return str(self._live), 0.0

    def finish(self, audio):
        """Return the final text of the phrase."""
        live = str(self._live)
        words = self._model.read(audio, self.language)
        self.discard()
        missed = not words or (len(live) > 40 and len(words) < len(live) / 2)
        return live if missed else words

    def discard(self):
        self._heard = []  # the phrase so far
        self._unread = 0.0  # seconds since the last reading
        self._live = SteadyText()
