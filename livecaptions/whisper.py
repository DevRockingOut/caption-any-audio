"""Whisper, a speech-to-text model that is accurate but reads only whole recordings."""

import re

import transcribe_cpp

from .audio import RATE
from .models import load

WHISPER_MODEL = "whisper-large-v3-turbo-Q8_0.gguf"
LANGUAGES = ("en", "fr")
TELLING = 3 * RATE  # samples that are enough to tell the language

# Whisper learned from subtitles, so under music or noise it can write their credits.
CREDITS = re.compile(r"amara\.org|sous-?titreur|sous-titr(?:age|es) (?:par|réalisés|st\b|fr\b|société)"
                     r"|subtitles by|captions? by|transcription by", re.IGNORECASE)
# It writes these there too, but people also say them.
SMALL_TALK = {"so", "music", "musique", "amen", "okay", "merci", "merci d'avoir regardé",
              "merci d'avoir regardé cette vidéo",
              "thank you", "thank you for watching", "thanks for watching", "you", "bye"}
# It can also get stuck: three or more words, at least four times in a row.
LOOP = re.compile(r"\b(\w+(?:\W+\w+){2,9}?)(?:\W+\1\b){3,}", re.IGNORECASE)
# English and French need no other letters than these, so anything else is made up.
FOREIGN = re.compile(r"[^\W\d_a-zA-ZÀ-ÿŒœŸ]")


def is_small_talk(text):
    return re.sub(r"[^\w' ]", "", text.lower().replace("’", "'")).strip() in SMALL_TALK


class Whisper:
    """`heard` is the language of the last recording that had words in it, or None."""

    def __init__(self):
        self._model = load(WHISPER_MODEL)
        self._session = self._model.session()
        self.heard = None
        self.device = self._model.device.description

    def read(self, audio, language=None, likely=None, quick=False):
        """Return the words in a recording of up to 30 seconds, or "" if there are none.

        With no `language`, Whisper decides. If it hears something other than
        English or French, it reads again as `likely`. `quick` skips the second
        tries it makes when it is unsure, which can take several times as long.

        Told that French is English, Whisper translates it. So for English it
        decides too, once there is enough sound to tell.
        """
        if language == "en" and len(audio) >= TELLING:
            language, likely = None, "en"
        text, heard = self._run(audio, language, quick)
        if language is None and text and heard not in LANGUAGES:
            heard = likely or "fr"
            text, _ = self._run(audio, heard, quick)
        made_up = (not re.search(r"\w", text)
                   or any(pattern.search(text) for pattern in (CREDITS, FOREIGN, LOOP)))
        if made_up:
            return ""
        self.heard = heard
        return text

    def _run(self, audio, language, quick):
        options = transcribe_cpp.WhisperRunOptions(temperature_inc=0.0) if quick else None
        try:
            result = self._session.run(audio, language=language, timestamps="none", family=options)
        except transcribe_cpp.OutputTruncated:  # it got stuck repeating itself
            return "", language
        return result.text.strip(), language or result.language
