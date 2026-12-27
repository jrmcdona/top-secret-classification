"""Follow-up questions by text. The Contact agent writes one question, and code decides whether it may be sent at all.

The phone is simulated: nothing leaves this system. The tipper's answers come in through POST /api/items/{id}/replies.
An answer becomes part of the tip, and the tip goes through every step again, from the rules on.

texting: idle (may ask) | asked (waits for an answer) | stopped (the tipper said STOP) | closed (a person decided).
"""
import re

from .rules.router import full_text, is_danger
from .store import FIRST, active, add_hops, change_item, now_iso

QUESTIONS = 3  # at most, for one tip
REMOVED = "[link removed]"
# Anything that a program could open. A miss only means that a model sees the letters: nothing here ever opens one.
_LINK = re.compile(r"""(?:[a-z][a-z0-9+.-]{1,20}://|www\.|(?:geo|mailto|tel|data|javascript):(?=\S))[^\s<>"']+
    |(?<![@\w.-])(?:[\w-]+\.)+(?:[a-z]{2,24}/[^\s<>"']*|(?:com|net|org|info|io|gl|ly|app|co|me|link|page|dev|gov|edu|biz|xyz|site|online|nl|uk|de|fr|eu)(?::\d+)?(?:[?#][^\s<>"']*)?(?![\w.-]*\w))""", re.I | re.X)
_FILLER = set("a an and at is it its it's the this that here there here's in on see look click open link url map maps google apple location place spot pin address for you my our exactly".split())
# Written by code, because the only thing to ask is known. The second is for someone who sends a link again.
PLACE = ("We can't open links. What is the street address, or a landmark close to it?", "In words, please, without a link: which street is it on, or what stands next to it?")
# Also written by code. It says nothing about who we are looking for.
NAME = "What is the person's full name? Please spell it."
# Someone may be hurt. Broad on purpose: a word too many only means that nobody is texted.
_HARM = re.compile(r"\b(?:guns?|knife|knives|rifles?|pistols?|weapons?|armed|bombs?|hostages?|kidnap\w*|bleed\w*|blood|shots?|shoot\w*|stab\w*|kill\w*|hurt\w*|dead|die[sd]?|threat\w*|held|holding|tied|locked|trapped|scream\w*|crying|help|hiding|afraid|scared|follow\w*|police)\b", re.I)
_PHONE = re.compile(r"^\+?[\d\s().-]{7,25}$")
_STOP = re.compile(r"^\W*(stop|stop ?all|unsubscribe|cancel|end|quit|no more)\W*$", re.I)


def is_phone(contact: str | None) -> bool:
    return bool(contact and _PHONE.match(contact.strip()) and 7 <= sum(c.isdigit() for c in contact) <= 15)


def replies(item: dict) -> list[str]:
    return [m["text"] for m in item.get("thread") or [] if m["from"] == "tipper"]


def without_links(text: str | None) -> str | None:
    return _LINK.sub(REMOVED, text) if text else text


def only_a_link(text: str) -> bool:
    """True if nothing is left to use once the link is gone. "Here it is:" is nothing."""
    return bool(_LINK.search(text)) and not [w for w in re.findall(r"[\w'’]+", _LINK.sub(" ", text)) if w.casefold().replace("’", "'") not in _FILLER]


def for_agents(item: dict) -> dict:
    """The item as a model may see it. Every agent reads the subject, the text, and the conversation from here, and never from the item itself."""
    clean = {"subject": without_links(item["subject"]), "text": without_links(item["text"])}
    return {**item, **clean, "thread": [{**m, "text": without_links(m["text"])} for m in item.get("thread") or []]}


def place_question(item: dict) -> str | None:
    """What to ask when the last answer was only a link. None: it wasn't."""
    said = replies(item)
    if not said or not only_a_link(said[-1]):
        return None
    asked = {m["text"] for m in item["thread"] if m["from"] == "contact"}
    return next((q for q in PLACE if q not in asked), PLACE[-1])


def words(item: dict) -> str:
    """Everything the tipper said: the tip, and then the answers. Never our own questions, or a question could become a fact."""
    return full_text(item["subject"], "\n".join(t for t in (item["text"], *replies(item)) if t))


def may_ask(item: dict, danger: bool = False) -> bool:
    """Never when someone may be in danger: a phone that lights up can give a person away. Local Authorities are alerted for that.
    One exception, by the owner's decision: the name, when the only danger is that the wanted person is there now."""
    asked, read = sum(m["from"] == "contact" for m in item.get("thread") or []), item["steps"].get("intake") or {}
    if not item.get("followUp") or item.get("texting") != "idle" or asked >= QUESTIONS or danger:
        return False
    if (item["route"] or {}).get("alert") or read.get("danger"):
        return ask_name(item) and read.get("harm") is False and not _HARM.search(full_text(words(item), item.get("draft")))
    return True


def ask_name(item: dict) -> bool:
    """A recording that has only part of the name, and nobody has asked yet."""
    return bool((item["steps"].get("intake") or {}).get("nameUnclear")) and NAME not in [m["text"] for m in item.get("thread") or []]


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
    n, stop, link = d.get("replies", 0) + 1, bool(_STOP.match(text)), only_a_link(text)
    left = sum(m["from"] == "contact" for m in d["thread"]) < QUESTIONS
    await add_hops(db, item_id, d["caseId"], f"reply:{n}", [
        (d["from"], "contact", "result", "The tipper wants no more texts" if stop else "The tipper sent only a link. Nobody opens it" if link else "The tipper answered"),
        *([("contact", "vault", "result", "A link can't be used, and no questions are left")] if link and not left else [])])

    def change(d: dict):
        if d["texting"] != "asked" or d.get("replies", 0) + 1 != n:
            return False
        d["thread"].append({"from": "tipper", "text": text, "at": now_iso()})
        d.update(replies=n, texting="stopped" if stop else "idle")
        if stop:
            return
        if link:  # nothing new to judge, so what the agents and the duty officer had before still stands
            if left and not d["next"]:
                d.update(next="contact", claimedBy=None, claimUntil=0, tries=0)
            return
        d["steps"].pop("classify", None)  # the new words have to be judged too. The mark itself never goes down: see worker.mark
        d.update(next="mark", status="received", claimedBy=None, claimUntil=0, tries=0, fixes=0, rounds=0)
        if is_danger(words(d)):
            d["rank"] = d["arrival"] - FIRST
        if (d.get("review") or {}).get("state") in ("open", "trying"):
            d["review"] = {**d["review"], "state": "closed", "by": "tipper"}
    return "ok" if await change_item(db, item_id, change) else "closed"
