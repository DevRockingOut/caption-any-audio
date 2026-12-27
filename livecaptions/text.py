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
