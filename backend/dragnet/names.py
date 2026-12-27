"""Finds a fugitive's name when it is spelled the way it sounds: "Ray Coulter" for Ray Colter. Speech models and callers both do that.

It only finds. What a found name means is decided by the rules, which are the same as the website's.
"""
import re
import unicodedata
from functools import lru_cache

_WORD, _BETWEEN = re.compile(r"[^\W\d_]+"), re.compile(r"[\s\-'’.]{1,3}")
_SOUNDS = [(re.compile(a), b) for a, b in (
    (r"eaux?$", "o"), (r"^(wr)", "r"), (r"^(kn|gn)", "n"), (r"stl", "sl"), (r"[qk]v", "k"), (r"cht", "kt"), (r"tch", "ch"), (r"sch|sh|ch", "j"), (r"ph", "f"), (r"gh", ""), (r"c(?=[eiy])", "s"), (r"[cq]|ck", "k"),
    (r"x", "ks"), (r"z", "s"), (r"v", "f"), (r"th", "t"), (r"dt", "t"), (r"(?<!^)h|(?<!^)w", ""))]


@lru_cache(4096)
def sound(word: str) -> str:
    """The consonants, as they sound. A vowel counts only at the start."""
    w = "".join(c for c in unicodedata.normalize("NFKD", word.lower()) if c.isascii() and c.isalpha())
    for pattern, by in _SOUNDS:
        w = pattern.sub(by, w)
    w = ("a" if w[:1] and w[0] in "aeiouy" else "") + re.sub(r"[aeiouy]", "", w)
    return re.sub(r"(.)\1+", r"\1", w)


def spellings(text: str, names: list[str]) -> dict[str, list[str]]:
    """For each name that is in the text, how it is written there. Only the whole name counts: too many people share a first or a last one."""
    want, sizes = {}, set()
    for name in names:
        parts = [sound(w) for w in _WORD.findall(name)]
        if len(parts) > 1:
            want["".join(parts)] = name
            sizes |= {len(parts), len(parts) + 1} | ({len(parts) - 1} if len(parts) > 2 else set())  # "Van de Hey", "Thibodeauxlane"
    words, found = [(m.start(), m.end(), sound(m[0])) for m in _WORD.finditer(text)], {}
    starts = {w[:1] for w in want}
    for i, (start, _, heard) in enumerate(words):
        if heard[:1] not in starts:
            continue
        for n in range(1, max(sizes, default=0)):
            if i + n >= len(words) or not _BETWEEN.fullmatch(text, words[i + n - 1][1], words[i + n][0]):
                break
            heard += words[i + n][2]
            if n + 1 in sizes and heard in want:
                found.setdefault(want[heard], []).append(text[start:words[i + n][1]])
    return found


def spelled_right(text: str, name: str) -> str:
    """With the name as the case has it, so that code which hides the name finds it."""
    for written in dict.fromkeys(spellings(text, [name]).get(name, [])):
        text = text.replace(written, name)
    return text


def half_heard(text: str, names: list[str]) -> bool:
    """True if a part of a name is in the text, and none of the names as a whole: "Dwight Tillery" for Wade Tillery."""
    if spellings(text, names) or any(re.search(rf"\b{re.escape(n)}\b", text, re.I) for n in names):
        return False
    parts = {s for n in names for w in _WORD.findall(n) if len(s := sound(w)) > 1}
    return any(m[0][0].isupper() and sound(m[0]) in parts for m in _WORD.finditer(text))
