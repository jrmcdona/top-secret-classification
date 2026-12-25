"""How secret is it? Python version of frontend/rules/classify.js. A suggestion: a person confirms Secret and above."""
from .js import js

LEVELS = ["Unclassified", "Sensitive", "Secret", "Top Secret"]
_RULES = [
    ("Top Secret", js(r"\b(asset|intercept|source codename)\s+[A-Z]{3,}", ignore_case=False), "It names a hidden source"),
    ("Secret", js(r"\b(judge|senator|witness)('s)?\b"), "Someone under protection is in it"),
    ("Secret", js(r"\b(bank|account|wire|money)\b.{0,30}\b(in|to|from)\s+(Macau|Zurich|Cyprus|Panama|Tallinn|the Caymans)\b"), "Foreign bank records"),
    ("Secret", js(r"\b(being held|hostage|kidnapp?ed|ransom)\b"), "A life depends on it staying quiet"),
]


def classify(text: str = "", names: list[str] | tuple[str, ...] = (), source: str = "") -> dict:
    hits = [(level, why) for level, pattern, why in _RULES if pattern.search(text)]
    if source == "stations" and not hits:
        hits = [("Secret", "It came from overseas")]
    if not hits:
        named = any(n in text for n in names)
        hits = [("Sensitive", "It names a person in an open case") if named else ("Unclassified", "Nothing in it needs protecting")]
    level = max((h[0] for h in hits), key=LEVELS.index)
    return {"level": level, "why": [why for lv, why in hits if lv == level], "confirm": LEVELS.index(level) >= 2}
