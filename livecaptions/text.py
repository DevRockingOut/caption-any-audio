"""Punctuation clean-up. The model adds the punctuation itself."""

import re
from difflib import SequenceMatcher

FRENCH = set("le la les un une des du et est je tu il elle nous vous ils elles que qui dans "
             "pour pas ne ce cette avec sur au aux mais ou où ça c'est j'ai être avez".split())
ENGLISH = set("the an and is are i you he she we they that who in for not this with to of "
              "but or it it's i'm be have was do".split())
NBSP = "\u00a0"


def language_of(text):
    """"fr" or "en", judged by the words, or None if they give no answer."""
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text.lower().replace("’", "'"))
    french, english = sum(w in FRENCH for w in words), sum(w in ENGLISH for w in words)
    return "fr" if french > english else "en" if english > french else None


def looks_french(text, language=None):
    """The chosen language decides only when the words give no answer."""
    return (language_of(text) or language) == "fr"


def finished(text, language=None):
    """Text of a locked-in phrase. `language` is "en", "fr" or None for automatic."""
    text = " ".join(text.split())
    # A mark counts only at the end of a word, so 10:30 and web addresses stay as they are.
    text = re.sub(r"\s+([,.;:!?]+)(?=\s|$)", r"\1", text)
    if looks_french(text, language):
        text = re.sub(r"(?<=\w)([;:!?]+)(?=\s|$)", NBSP + r"\1", text)
    return text


def unfinished(text, language=None):
    """Text of a phrase still being spoken: its last mark is only a guess, so hide it."""
    return finished(text, language).rstrip(" .,;:!?…" + NBSP)


def _plain(word):
    return re.sub(r"[^\w']", "", word.lower().replace("’", "'"))


def share_found(words, other):
    """How much of `words`, 0 to 1, is also in `other`, in the same order."""
    old, new = [_plain(w) for w in words.split()], [_plain(w) for w in other.split()]
    matcher = SequenceMatcher(None, old, new, autojunk=False)
    return sum(m.size for m in matcher.get_matching_blocks()) / max(len(old), 1)


class SteadyText:
    """Live text from repeated readings of a growing phrase, without the flicker.

    A word is shown once two readings in a row agree on it, and then it stays.
    Only when two readings in a row agree on something quite different from what
    is shown do they replace it.
    """

    def __init__(self):
        self._shown = []
        self._last = []

    def __str__(self):
        return " ".join(self._shown)

    def update(self, reading):
        words, last = reading.split(), self._last
        self._last = words
        agreed = _same_start(last, words)
        if agreed > 2 and all(share_found(str(self), " ".join(r)) < 0.5 for r in (last, words)):
            self._shown = words[:agreed]
            return
        start, before = self._end_of_shown(words), self._end_of_shown(last)
        if start is None or before is None:
            return
        more = words[start:start + _same_start(last[before:], words[start:])]
        if more and self._shown and _plain(self._shown[-1]) == _plain(words[start - 1]):
            self._shown[-1] = words[start - 1]  # only now is the mark after it more than a guess
        self._shown += more

    def _end_of_shown(self, words):
        """Where the words that are not shown yet begin in a reading, or None if unclear."""
        if not self._shown:
            return 0
        matcher = SequenceMatcher(None, [_plain(w) for w in self._shown],
                                  [_plain(w) for w in words], autojunk=False)
        matches = [m for m in matcher.get_matching_blocks() if m.size]
        if not matches:
            return None
        last = matches[-1]
        end = last.b + last.size + len(self._shown) - (last.a + last.size)
        return end if end <= len(words) else None


def _same_start(one, other):
    """How many words two readings have in common before the first difference."""
    count = 0
    for a, b in zip(one, other):
        if _plain(a) != _plain(b):
            break
        count += 1
    return count
