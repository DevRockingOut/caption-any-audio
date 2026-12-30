"""Reads whole recordings with the model that is in an engine's folder."""

import re

import transcribe_cpp

from .audio import RATE
from .models import LANGUAGES, MODELS, load, only_model
from .text import share_found

ENGINES = ("accurate", "balanced", "light")  # the names of their folders in `models`


class Engine:
    """Some models skip everything in one language when someone changes to another in the
    middle of a sentence. If the folder has another folder in it, called `helper`, the
    model in there reads the same sound to show when words are missing.
    """

    def __init__(self, name):
        folder = MODELS / name
        self._main, self._helper = _reader(folder), None
        if (folder / "helper").is_dir():
            self._helper = _reader(folder / "helper")
        self.device = self._main.device

    def read(self, audio, language=None):
        """Return the words in a recording, or "" if there are none.

        With no `language`, the model decides.
        """
        words = self._main.read(audio, language)
        if not words or not self._helper:  # under music the helper can make up words
            return words
        other = self._helper.read(audio, language)
        return other if skipped_words(words, other) else words


def skipped_words(words, other):
    """True if `other` has nearly all of `words` and clearly more besides."""
    extra = len(other.split()) - len(words.split())
    return extra >= 3 and extra >= 0.2 * len(words.split()) and share_found(words, other) >= 0.7


def _reader(folder):
    model = load(only_model(folder))
    return (WhisperReader if model.arch == "whisper" else Reader)(model)


class Reader:
    """Any model that needs no special care."""

    def __init__(self, model):
        self._model = model
        self._session = model.session()
        self._heard = "fr"  # the language of the last recording that had words in it
        self.device = model.device.description

    def read(self, audio, language=None):
        """If the model says it hears something other than English or French, it reads
        again as the one it heard last."""
        text, heard = self._run(audio, language)
        if language is None and text and heard and heard not in LANGUAGES:
            text, heard = self._run(audio, self._heard)
        if heard in LANGUAGES:
            self._heard = heard
        return text

    def _run(self, audio, language):
        try:
            result = self._session.run(audio, language=language, timestamps="none")
        except transcribe_cpp.OutputTruncated:  # it got stuck repeating itself
            return "", None
        return result.text.strip(), result.language


class WhisperReader(Reader):
    """Whisper translates French if told that it is English, so then it decides for itself
    once there is enough sound to tell. Under music it can also make up words."""

    TELLING = 3 * RATE  # samples
    # Whisper learned from subtitles, so it can write their credits.
    CREDITS = re.compile(r"amara\.org|sous-?titreur|sous-titr(?:age|es) (?:par|réalisés|st\b|fr\b"
                         r"|société)|subtitles by|captions? by|transcription by", re.IGNORECASE)
    # It can get stuck: three or more words, at least four times in a row.
    LOOP = re.compile(r"\b(\w+(?:\W+\w+){2,9}?)(?:\W+\1\b){3,}", re.IGNORECASE)

    def read(self, audio, language=None):
        if language == "en" and len(audio) >= self.TELLING:
            language = None
        text = super().read(audio, language)
        made_up = not re.search(r"\w", text) or self.CREDITS.search(text) or self.LOOP.search(text)
        return "" if made_up else text
