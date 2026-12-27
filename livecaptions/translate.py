"""Corrects finished phrases, and translates them between English and French.

Both use a model in Ollama, on this computer.
"""

import json
import queue
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from difflib import SequenceMatcher

from . import text

ADDRESS = "http://127.0.0.1:11434/api/chat"
NAMES = {"en": "English", "fr": "French"}
KEEP_LOADED = 15  # minutes after the last use
LOAD_TIMEOUT = 90  # seconds. Loading the model took 27 s on the laptop.
# A loaded model answers in about half a second. Ollama hung once in testing, and a hung request
# must not hold up the phrases after it for long.
TIMEOUT = 10
# Without a proxy, so that captions cannot leave the computer.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ask(model, messages, timeout):
    """Send a chat to Ollama and return the answer. Without messages it only loads the model."""
    body = {"model": model, "messages": messages, "stream": False, "think": False,
            "keep_alive": f"{KEEP_LOADED}m",
            "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 400}}
    request = urllib.request.Request(ADDRESS, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with _opener.open(request, timeout=timeout) as answer:
        return json.load(answer)["message"]["content"]


def translate(model, words, target, timeout=LOAD_TIMEOUT):
    # The target is named because Gemma returns English unchanged if it has to work it out.
    answer = ask(model, [
        {"role": "system", "content": f"Translate the caption into {NAMES[target]}. "
                                      "Reply with the translation only."},
        {"role": "user", "content": words}], timeout)
    return text.finished(answer, target)


def correct(model, words, earlier, timeout=LOAD_TIMEOUT):
    """Fix misheard words. `earlier` is the phrases before this one."""
    answer = ask(model, [
        {"role": "system", "content":
            "You correct speech recognition mistakes in live captions, in English or French. "
            "Change only words that were clearly misheard, using the earlier captions as context. "
            "Never translate, rephrase, shorten or fix the speaker's grammar. If unsure, leave the "
            "caption as it is. Reply with the caption only."},
        {"role": "user", "content": f"Earlier captions: {' '.join(earlier) or '(none)'}\n"
                                    f"Caption to correct: {words}"}], timeout)
    return text.small_fixes(words, answer)


def explain(error, model):
    if isinstance(error, urllib.error.HTTPError):
        if error.code == 404:
            return f"Cannot use Ollama: {model} is not installed."
        return f"Cannot use Ollama: it reported error {error.code}."
    if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
        return "Ollama took too long to answer."
    if isinstance(error, OSError):
        return "Cannot correct or translate: Ollama is not running."
    return f"Cannot correct or translate. {type(error).__name__}: {error}"


class Translator(threading.Thread):
    """Works through phrases in order on its own thread, so that captions never wait for it.

    on_problem(message) is called from this thread, with "" once it works again.
    """

    def __init__(self, model, on_problem):
        super().__init__(daemon=True)
        self._model, self._on_problem = model, on_problem
        self._waiting = queue.SimpleQueue()
        self._loaded_until = 0.0  # time.monotonic()
        self._earlier = deque(maxlen=3)  # phrases, which help to correct the next one
        self._language = None  # of the last phrase that made it clear

    def warm_up(self):
        """Load the model before the first phrase needs it."""
        self._waiting.put(None)

    def add(self, words, language, fix, other_language, on_done):
        """Correct a phrase if `fix`, then translate it if `other_language`.

        `language` is the chosen one, or None for automatic. on_done(correction, translation,
        is_newest) is called from this thread, with "" for what there is none of. `is_newest`
        is False if more phrases are waiting already.
        """
        self._waiting.put((words, language, fix, other_language, on_done))

    def run(self):
        while True:
            job = self._waiting.get()
            correction = translation = problem = ""
            try:
                if job is None:
                    self._use(ask, [])
                else:
                    words, language, fix, other_language, _ = job
                    if fix:
                        fixed = self._use(correct, words, list(self._earlier))
                        correction = fixed if fixed != words else ""
                    if other_language:
                        translation = self._translate(correction or words, language)
            except Exception as error:
                self._loaded_until = 0.0
                problem = explain(error, self._model)
            self._on_problem(problem)
            if job is not None:
                self._earlier.append(correction or job[0])
                job[-1](correction, translation, self._waiting.empty())

    def _use(self, action, *details):
        """Call one of the functions above, waiting longer if the model may have to load."""
        loaded = time.monotonic() < self._loaded_until
        result = action(self._model, *details, TIMEOUT if loaded else LOAD_TIMEOUT)
        self._loaded_until = time.monotonic() + (KEEP_LOADED - 1) * 60
        return result

    def _translate(self, words, language):
        # A phrase such as "Bonjour." does not give its language away.
        source = text.language_of(words) or language or self._language
        if source is None:
            return ""
        self._language = source
        return self._use(translate, words, "en" if source == "fr" else "fr")
