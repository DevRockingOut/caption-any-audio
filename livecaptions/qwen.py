"""Qwen3-ASR, a speech-to-text model trained on songs and noisy sound, that reads only whole recordings."""

import transcribe_cpp

from .models import load

QWEN_MODEL = "Qwen3-ASR-1.7B-Q8_0.gguf"


class Qwen:
    def __init__(self):
        self._model = load(QWEN_MODEL)
        self._session = self._model.session()
        self._heard = "fr"  # the language of the last recording that had words in it
        self.device = self._model.device.description

    def read(self, audio, language=None):
        """Return the words in a recording, or "" if there are none.

        With no `language`, the model decides. If it hears something other than English
        or French, it reads again as the one it heard last.
        """
        try:
            result = self._session.run(audio, language=language, timestamps="none")
            if language is None and result.text and result.language not in ("en", "fr"):
                result = self._session.run(audio, language=self._heard, timestamps="none")
        except transcribe_cpp.OutputTruncated:  # it got stuck repeating itself
            return ""
        if result.language in ("en", "fr"):
            self._heard = result.language
        return result.text.strip()
