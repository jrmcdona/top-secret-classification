"""Follow-up questions by text. The Contact agent writes one question, and code decides whether it may be sent at all.

The phone is simulated: nothing leaves this system. The tipper's answers come in through POST /api/items/{id}/replies.
An answer becomes part of the tip, and the tip goes through every step again, from the rules on.

texting: idle (may ask) | asked (waits for an answer) | stopped (the tipper said STOP) | closed (a person decided).
"""
import re

from .rules.router import full_text, is_danger
from .store import FIRST, active, add_hops, change_item, now_iso

QUESTIONS = 3  # at most, for one tip
_PHONE = re.compile(r"^\+?[\d\s().-]{7,25}$")
_STOP = re.compile(r"^\W*(stop|stop ?all|unsubscribe|cancel|end|quit|no more)\W*$", re.I)


def is_phone(contact: str | None) -> bool:
    return bool(contact and _PHONE.match(contact.strip()) and 7 <= sum(c.isdigit() for c in contact) <= 15)


def replies(item: dict) -> list[str]:
    return [m["text"] for m in item.get("thread") or [] if m["from"] == "tipper"]


def words(item: dict) -> str:
    """Everything the tipper said: the tip, and then the answers. Never our own questions, or a question could become a fact."""
    return full_text(item["subject"], "\n".join(t for t in (item["text"], *replies(item)) if t))


def may_ask(item: dict, danger: bool = False) -> bool:
    """Never when someone may be in danger: a phone that lights up can give a person away. The duty officer is awake for that."""
    asked = sum(m["from"] == "contact" for m in item.get("thread") or [])
    return bool(item.get("followUp") and item.get("texting") == "idle" and asked < QUESTIONS and not danger
                and not (item["route"] or {}).get("alert") and not (item["steps"].get("intake") or {}).get("danger"))


def missing(item: dict) -> str:
    """Why we ask. All that the agent hears about what we know. So it has nothing from the case file to give away."""
    if not item["caseId"]:
        return "It isn't clear who this is about"
    if not (item["steps"].get("intake") or {}).get("facts"):
        return "There is nothing in it yet that someone could check"
    return "The details are too few, or fit too many people, to be sure that it is the right person"


async def reply(db, item_id: str, text: str) -> str:
    """ok | missing | closed. Two answers at once: the first one wins."""
    d = await db.get("items", item_id, item_id)
    if not d or not await active(db, item_id) or not d.get("followUp"):
        return "missing"
    if d["texting"] != "asked":
        return "closed"
    n, stop = d.get("replies", 0) + 1, bool(_STOP.match(text))
    await add_hops(db, item_id, d["caseId"], f"reply:{n}", [(d["from"], "contact", "result", "The tipper wants no more texts" if stop else "The tipper answered")])

    def change(d: dict):
        if d["texting"] != "asked" or d.get("replies", 0) + 1 != n:
            return False
        d["thread"].append({"from": "tipper", "text": text, "at": now_iso()})
        d.update(replies=n, texting="stopped" if stop else "idle")
        if stop:
            return
        d["steps"].pop("classify", None)  # the new words have to be judged too. The mark itself never goes down: see worker.mark
        d.update(next="mark", status="received", claimedBy=None, claimUntil=0, tries=0, fixes=0, rounds=0)
        if is_danger(words(d)):
            d["rank"] = d["arrival"] - FIRST
        if (d.get("review") or {}).get("state") in ("open", "trying"):
            d["review"] = {**d["review"], "state": "closed", "by": "tipper"}
    return "ok" if await change_item(db, item_id, change) else "closed"
