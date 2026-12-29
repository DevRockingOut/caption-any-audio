"""Cohere Transcribe, a speech-to-text model that is accurate but reads only whole recordings."""

import transcribe_cpp

from .models import load
from .text import share_found

LARGE_MODEL = "cohere-transcribe-2.0-Q8_0.gguf"
SMALL_MODEL = "cohere-transcribe-2.0-nano-Q8_0.gguf"


class Cohere:
    """The large model makes fewer mistakes, but when someone changes language in the
    middle of a sentence it can skip everything in one of the two. The small model
    seldom does, so it reads the same sound to show when words are missing.
    """

    def __init__(self):
        self._models = [load(LARGE_MODEL), load(SMALL_MODEL)]
        self._large, self._small = [model.session() for model in self._models]
        self.device = self._models[0].device.description

    def read(self, audio, language=None):
        """Return the words in a recording, or "" if there are none.

        With no `language`, the models decide.
        """
        words = _run(self._large, audio, language)
        if not words:  # under music the small model can make up words
            return ""
        other = _run(self._small, audio, language)
        return other if skipped_words(words, other) else words


class SmallCohere:
    """Only the small model, for weaker computers."""

    def __init__(self):
        self._model = load(SMALL_MODEL)
        self._session = self._model.session()
        self.device = self._model.device.description

    def read(self, audio, language=None):
        """As for Cohere."""
        return _run(self._session, audio, language)


def _run(session, audio, language):
    try:
        return session.run(audio, language=language, timestamps="none").text.strip()
    except transcribe_cpp.OutputTruncated:  # it got stuck repeating itself
        return ""


def skipped_words(words, other):
    """True if `other` has nearly all of `words` and clearly more besides."""
    extra = len(other.split()) - len(words.split())
    return extra >= 3 and extra >= 0.2 * len(words.split()) and share_found(words, other) >= 0.7
