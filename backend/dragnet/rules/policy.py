"""Who may be told what. Python version of frontend/rules/policy.js. A simplified model for a story."""
from .classify import LEVELS

AGENCIES = {
    "fbi": {"name": "FBI", "clears": "Top Secret", "acts": True},
    "cia": {"name": "CIA", "clears": "Top Secret", "acts": False},
    "marshals": {"name": "US Marshals", "clears": "Secret", "acts": True},
    "border": {"name": "Border", "clears": "Secret", "acts": True},
    "fusion": {"name": "Fusion center", "clears": "Secret", "acts": False},
    "state": {"name": "State police", "clears": "Sensitive", "acts": True},
    "local": {"name": "Local police", "clears": "Sensitive", "acts": True},
}


def decide(p: dict, to: str) -> dict:
    """verdict: full | tearline | hold | deny.   human: before | after | none"""

    def out(verdict: str, rule: str, human: str = "none", masked: bool = False) -> dict:
        return {"to": to, "verdict": verdict, "rule": rule, "human": human, "masked": masked}

    a = AGENCIES.get(to)
    if not a:
        return out("deny", "Unknown recipient")
    if to == p["origin"]:
        return out("deny", "Already has it")
    if to == "cia" and not p["foreign"]:
        return out("deny", "Domestic matter. Not the CIA’s business")
    if to not in p["needs"]:
        return out("deny", "No need to know")
    if not p["sourced"]:
        return out("hold", "No source behind it", "before")
    above = LEVELS.index(p["level"]) > LEVELS.index(a["clears"])
    masked = bool(p["usPerson"] and p["origin"] == "cia" and to not in (p.get("needsName") or []))
    if p["danger"] and a["acts"]:
        if above or p["originatorControl"]:
            return out("tearline", "Life at risk. Send what they need to act, now", "after", masked)
        return out("full", "Life at risk. Send now", "after", masked)
    if p["originatorControl"] and not p["consent"]:
        return out("hold", "The originator has to agree first", "before", masked)
    if above:
        if p.get("tearline"):
            return out("tearline", f"Above {a['clears']}. Tear line only", "before", masked)
        return out("hold", f"Above {a['clears']}, and no tear line exists", "before", masked)
    return out("full", "Cleared, and needs it", "before" if LEVELS.index(p["level"]) >= 2 else "none", masked)


def compose(p: dict, d: dict) -> dict | None:
    """What actually leaves the building. A tear line never carries the source or the full report."""
    if d["verdict"] not in ("full", "tearline"):
        return None
    name = "a US person" if d["masked"] else p["name"]
    if d["verdict"] == "tearline":
        tearline = p.get("tearline")
        text = "Act now. Details follow." if tearline is None else tearline
        return {"level": AGENCIES[d["to"]]["clears"], "text": text.replace(p["name"], name)}
    if p["originatorControl"]:
        return {"level": p["level"], "text": p["headline"].replace(p["source"], "A source").replace(p["name"], name)}
    return {"level": p["level"], "text": p["headline"].replace(p["name"], name), "source": p["source"]}
