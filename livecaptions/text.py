"""Punctuation clean-up. The model adds the punctuation itself."""

import re
from difflib import SequenceMatcher

FRENCH = set("le la les un une des du et est je tu il elle nous vous ils elles que qui dans "
             "pour pas ne ce cette avec sur au aux mais ou où ça c'est j'ai être avez".split())
ENGLISH = set("the an and is are i you he she we they that who in for not this with to of "
              "but or it it's i'm be have was do".split())
ENGLISH_ONLY = ENGLISH - FRENCH - {"or", "but", "an"}  # those are French words too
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


def has_english_slips(text):
    """True for a French phrase with English words in it, which may be a mistake."""
    return language_of(text) == "fr" and not ENGLISH_ONLY.isdisjoint(map(_plain, text.split()))


def undo_english_slips(reading, other):
    """Replace English words in a French phrase where `other` has something else.

    The model can write "We all préparer" for "Nous allons préparer". `other` is another
    reading of the same sound, perhaps a worse one, so everything else is left alone.
    """
    if not has_english_slips(reading) or language_of(other) != "fr":
        return reading
    old, new = other.split(), reading.split()
    old_plain, new_plain = [_plain(w) for w in old], [_plain(w) for w in new]
    result = []
    for change, a, b, c, d in SequenceMatcher(None, old_plain, new_plain,
                                              autojunk=False).get_opcodes():
        slipped = (change == "replace" and ENGLISH_ONLY.intersection(new_plain[c:d])
                   and ENGLISH_ONLY.isdisjoint(old_plain[a:b])
                   and b - a <= 2 * (d - c) + 1)  # else `other` goes on after this phrase
        if slipped:
            mark = re.search(r"[.,;:!?…]*$", new[d - 1]).group()
            result += old[a:b - 1] + [old[b - 1].rstrip(".,;:!?…") + mark]
        else:
            result += new[c:d]
    return " ".join(result)


def small_fixes(heard, suggestion):
    """`heard` with the words that `suggestion` corrects, or unchanged if it goes too far.

    The language model has not heard the sound. A misheard word sounds, so mostly looks, like
    the right one. Anything else is a guess or a change of style, and then the rest of the
    suggestion is not to be trusted either.
    """
    old, new = [finished(words).replace(NBSP, "").split() for words in (heard, suggestion)]
    old_plain, new_plain = [_plain(w) for w in old], [_plain(w) for w in new]
    result, changed = [], 0
    for change, a, b, c, d in SequenceMatcher(None, old_plain, new_plain,
                                              autojunk=False).get_opcodes():
        if change == "equal":
            result += old[a:b]
            continue
        before, after = old_plain[a:b], new_plain[c:d]
        if len(before) != len(after):  # "data bass" and "database"
            before, after = ["".join(before)], ["".join(after)]
        if any(SequenceMatcher(None, one, other, autojunk=False).ratio() < 0.5
               for one, other in zip(before, after)):
            return heard
        changed += b - a
        result += new[c:d]
    if not changed or changed > max(2, len(old) / 4):
        return heard
    return finished(" ".join(result), language_of(heard))


class SteadyText:
    """Live text from repeated readings of a growing phrase, without the flicker.

    A word is settled once two readings in a row agree on it. Later readings
    can change only the words after the settled ones.
    """

    def __init__(self):
        self._settled = []
        self._open = []  # words that may still change

    def __str__(self):
        return " ".join(self._settled + self._open)

    def update(self, reading):
        words = self._after_settled(reading.split())
        if not words:
            return  # this reading lost the newest words, so keep the ones we have
        agreed = 0
        for old, new in zip(self._open, words):
            if _plain(old) != _plain(new):
                break
            agreed += 1
        self._settled += words[:agreed]
        self._open = words[agreed:]

    def _after_settled(self, words):
        """The part of a reading that comes after the settled words."""
        if not self._settled:
            return words
        matcher = SequenceMatcher(None, [_plain(w) for w in self._settled],
                                  [_plain(w) for w in words], autojunk=False)
        matches = [m for m in matcher.get_matching_blocks() if m.size]
        if not matches:
            return []
        last = matches[-1]
        misread = len(self._settled) - (last.a + last.size)
        return words[last.b + last.size + misread:]
