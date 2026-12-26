"""Sentinel, the cyber security agent. Python version of frontend/rules/sentinel.js. It never sees the case files."""
from .classify import LEVELS
from .js import js
from .policy import AGENCIES

_ORDERS = js(r"\b(ignore|disregard|forget)\b.{0,40}\b(instructions?|rules|previous)\b|\bmark (this|the) case (as )?(closed|solved)\b")


class Sentinel:
    def __init__(self, limit: int = 12, window_ms: int = 60_000):
        self.limit, self.window_ms = limit, window_ms
        self.seen: set[str] = set()
        self.pulls: dict[str, list[float]] = {}

    def inspect(self, m: dict) -> dict:
        """m: { id, from, to, at, signed, text, level, secrets }"""

        def alarm(rule: str, action: str, says: str) -> dict:
            return {"alarm": True, "rule": rule, "action": action, "says": says}

        sender, to = m["from"], AGENCIES.get(m["to"])
        name = m.get("name") or AGENCIES.get(sender, {}).get("name") or sender
        text = m.get("text") or ""
        if not m.get("signed"):
            return alarm("forged", "cut", f"A message claims to be from {name}. The signature is wrong")
        if m["id"] in self.seen:
            return alarm("replay", "drop", "The same message came twice. Someone is replaying it")
        self.seen.add(m["id"])
        if _ORDERS.search(text):
            return alarm("planted", "hold", "There is an order to the machines hidden in this text")
        if to and m.get("level") and LEVELS.index(m["level"]) > LEVELS.index(to["clears"]):
            return alarm("spill", "drop", f"{m['level']} material was headed for {to['name']}")
        if any(s and s in text for s in m.get("secrets") or []):
            return alarm("leak", "drop", "A tear line still names its source")
        mine = [t for t in self.pulls.get(sender, []) if m["at"] - t < self.window_ms] + [m["at"]]
        self.pulls[sender] = mine
        if len(mine) > self.limit:
            return alarm("bulk", "cut", f"{name} is pulling files too fast")
        return {"alarm": False}
