"""Whisper, a speech-to-text model that is accurate but reads only whole recordings."""

import re

import transcribe_cpp

from .models import load

WHISPER_MODEL = "whisper-large-v3-turbo-Q8_0.gguf"
LANGUAGES = ("en", "fr")

# Whisper learned from subtitles, so under music or noise it can write their credits.
CREDITS = re.compile(r"amara\.org|sous-?titreur|sous-titr(?:age|es) (?:par|réalisés|st\b|fr\b|société)"
                     r"|subtitles by|captions? by|transcription by", re.IGNORECASE)
# It writes these there too, but people also say them.
SMALL_TALK = {"merci", "merci d'avoir regardé cette vidéo", "merci d'avoir regardé",
              "thank you", "thank you for watching", "thanks for watching", "you", "bye"}


def is_small_talk(text):
    return re.sub(r"[^\w' ]", "", text.lower().replace("’", "'")).strip() in SMALL_TALK


class Whisper:
    def __init__(self):
        self._model = load(WHISPER_MODEL)
        self._session = self._model.session()
        self.device = self._model.device.description

    def read(self, audio, language=None, likely=None, quick=False):
        """Return the words in a recording of up to 30 seconds, or "" if there are none.

        With no `language`, Whisper decides. If it hears something other than
        English or French, it reads again as `likely`. `quick` skips the second
        tries it makes when it is unsure, which can take several times as long.
        """
        text, heard = self._run(audio, language, quick)
        if language is None and text and heard not in LANGUAGES:
            text, _ = self._run(audio, likely or "fr", quick)
        return "" if CREDITS.search(text) else text

    def _run(self, audio, language, quick):
        options = transcribe_cpp.WhisperRunOptions(temperature_inc=0.0) if quick else None
        try:
            result = self._session.run(audio, language=language, timestamps="none", family=options)
        except transcribe_cpp.OutputTruncated:  # it got stuck repeating itself
            return "", language
        return result.text.strip(), result.language
