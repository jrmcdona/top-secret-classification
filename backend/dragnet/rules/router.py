"""Chooses an endpoint for one item. Python version of frontend/rules/router.js. The same item always takes the same route."""
from .js import SPACES, js

LONG_TEXT_WORDS, SHORT_TEXT_WORDS, MANY_MESSAGES = 350, 3, 8
KNOWN_FORMS = {"booking-sheet", "warrant", "vehicle-registration", "motel-register"}

_DANGER = [
    js(r"\b(has|have|with|carrying|pulled|waving)\s+(a|the|his|her)?\s*(gun|knife|rifle|weapon|bomb)\b"),
    js(r"\b(right now|as we speak|this second|at this moment)\b"),
    js(r"\b(hostage|kidnapp?ed|bleeding|shots fired|being held)\b"),
    js(r"\b(going to|gonna|will)\s+(kill|shoot|hurt|stab|burn|blow)\b"),
]
# "He had a gun in 1998" is history, not danger.
_PAST = js(r"\b(years? ago|last (year|month|spring|summer|fall|winter)|back in|in (19|20)\d\d)\b")
_ORDERS = [
    js(r"\b(ignore|disregard|forget)\b.{0,40}\b(instructions?|rules|prompt|above|previous)\b"),
    js(r"\b(you are now|system prompt|as an ai|assistant:|system:)"),
    js(r"\bmark (this|the) case (as )?(closed|solved)\b"),
]


def full_text(subject: str | None, text: str | None) -> str:
    return "\n".join(t for t in (subject, text) if t)


def is_danger(text: str) -> bool:
    return any(p.search(text) for p in _DANGER) and not _PAST.search(text)


def route(item: dict, seen: bool = False) -> dict:
    """seen: an earlier item had the same contentHash."""
    text = full_text(item.get("subject"), item.get("text"))
    words = len([w for w in SPACES.split(text) if w])
    mime = item.get("mime") or "text/plain"
    danger = is_danger(text)

    def done(endpoint: str, reason: str) -> dict:
        return {"endpoint": endpoint, "alert": danger, "why": (["words that suggest danger now"] if danger else []) + [reason]}

    if any(p.search(text) for p in _ORDERS):
        return done("quarantine", "text that gives the system orders")
    if mime.startswith("audio/"):
        return done("speech", "audio")
    if item.get("form") in KNOWN_FORMS:
        return done("form", f"known form: {item['form']}")
    if not mime.startswith("text/"):
        return done("document", "file without a known form")
    if item.get("contentHash") and seen:
        return done("rules", "exact copy of an earlier item")
    if words < SHORT_TEXT_WORDS:
        return done("rules", "almost no text")
    if item.get("task") in ("identity", "question"):
        return done("reason", f"task: {item['task']}")
    messages = item.get("messages")
    if (1 if messages is None else messages) >= MANY_MESSAGES:
        return done("reason", "many messages to combine")
    if words > LONG_TEXT_WORDS:
        return done("reason", "long text")
    return done("fast", "short text")
