"""Cohere Transcribe, a speech-to-text model that is accurate and quick but reads only whole recordings."""

import transcribe_cpp

from .models import load

COHERE_MODEL = "cohere-transcribe-2.0-nano-Q8_0.gguf"


class Cohere:
    def __init__(self):
        self._model = load(COHERE_MODEL)
        self._session = self._model.session()
        self.device = self._model.device.description

    def read(self, audio, language=None):
        """Return the words in a recording, or "" if there are none.

        With no `language`, the model decides. If it is told the wrong one, it still
        writes the language it hears.
        """
        try:
            return self._session.run(audio, language=language, timestamps="none").text.strip()
        except transcribe_cpp.OutputTruncated:  # it got stuck repeating itself
            return ""
