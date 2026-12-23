"""The speech detector and the speech-to-text model. Both run on this computer."""

from pathlib import Path

import numpy as np
import transcribe_cpp

from .audio import RATE
from .text import SteadyText, has_english_slips, undo_english_slips

MODELS = Path(__file__).parents[1] / "models"
SPEECH_MODEL = MODELS / "nemotron-labs-unified-asr-0.6b-Q8_0.gguf"
DETECTOR_MODEL = MODELS / "silero-vad-v6.2-F32.gguf"

# How much sound the model waits for before it writes new words: chunk + right.
# Measured on the laptop on December 23, 2026 with a game running: "faster" got as many live
# words wrong as "accurate" but kept the graphics card busy 25-29% of the time, not 8-12%.
# 80 + 240 was quicker still, at 50-55%. 80 + 80 misheard clear French words.
SPEEDS = {
    "accurate": transcribe_cpp.ParakeetBufferedStreamOptions(left_ms=5600, chunk_ms=560, right_ms=560),
    "faster": transcribe_cpp.ParakeetBufferedStreamOptions(left_ms=5600, chunk_ms=160, right_ms=400),
}


class SpeechDetector:
    """Gives the probability, 0 to 1, that a 512-sample frame is speech.

    It misses voices that are sung, auto-tuned or under loud music. With
    `music` on, every audible frame counts as speech and the speech-to-text
    model decides whether there are words in it.
    """

    AUDIBLE = 0.02  # peak level, after boosting

    def __init__(self):
        self._model = transcribe_cpp.Model(DETECTOR_MODEL)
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
    """Writes live text while someone speaks, then re-reads the whole phrase.

    Call add() with sound as it arrives and finish() with the complete phrase.

    The model's live mode hears only a few seconds at a time and often writes
    nothing under loud music. With `music` on, the live text comes from
    re-reading the whole phrase so far instead. A re-read sometimes loses or
    changes words that earlier ones got right, so SteadyText holds them.

    `speed` is a key of SPEEDS and matters only while `music` is off. A change
    of either applies from the next phrase.
    """

    REREAD_EVERY = RATE  # samples of new sound

    def __init__(self):
        self._model = self._load()
        self.device = self._model.device.description
        self._session = self._model.session()
        self._stream = None
        self._heard = []  # the phrase so far, with `music` on
        self._unread = 0  # samples since the last re-read
        self._live = SteadyText()
        self.music = False
        self.speed = "accurate"
        self.language = None
        self._warm_up()

    @staticmethod
    def _load():
        cards = [d for d in transcribe_cpp.backends() if d.device_type == "gpu"]
        for card in sorted(cards, key=lambda d: "nvidia" not in d.description.lower()):
            try:
                return transcribe_cpp.Model(SPEECH_MODEL, device=card)
            except transcribe_cpp.TranscribeError:
                continue
        return transcribe_cpp.Model(SPEECH_MODEL, backend="cpu")

    def _warm_up(self):
        """The first use is slow, so do it before any captions are needed."""
        noise = np.random.default_rng(0).normal(0, 0.01, 8 * RATE).astype(np.float32)
        self.add(noise)
        self.finish(noise)

    def add(self, audio):
        """Return (text so far, seconds of sound still waiting), or None if unchanged."""
        if self._heard or (self.music and self._stream is None):
            return self._add_to_reread(audio)
        if self._stream is None:
            self._stream = self._session.stream(language=self.language, family=SPEEDS[self.speed])
        update = self._stream.feed(audio)
        if not update.result_changed:
            return None
        waiting = (update.input_received_ms - update.audio_committed_ms) / 1000
        return self._stream.text().display, waiting

    def _add_to_reread(self, audio):
        self._heard.append(audio)
        self._unread += len(audio)
        if self._unread < self.REREAD_EVERY:
            return None
        self._unread = 0
        self._live.update(self._read(np.concatenate(self._heard), self.language))
        return str(self._live), 0.0

    def finish(self, audio):
        """Return the final text of the phrase."""
        steady = str(self._live)
        live = steady or self._end_stream()
        words = self._read(audio, self.language)
        self.discard()
        if len(words) < len(steady) / 2:
            return steady
        words = undo_english_slips(words, live)
        if has_english_slips(words) and self.language != "fr":
            words = undo_english_slips(words, self._read(audio, "fr"))
        return words

    def _read(self, audio, language):
        return self._session.run(audio, language=language, timestamps="none").text

    def discard(self):
        self._heard = []
        self._unread = 0
        self._live = SteadyText()
        self._stop_stream()

    def _end_stream(self):
        """Stop the live mode and return its text, with the last words it was still holding."""
        if self._stream is None:
            return ""
        self._stream.finalize()
        words = self._stream.text().display
        self._stop_stream()
        return words

    def _stop_stream(self):
        if self._stream is not None:
            self._stream.reset()
            self._stream = None
