"""The six agents. Each runs in a container of its own: python -m dragnet intake

A model suggests here, and code decides: which case it is, whether a quote is real, what happens next, and who is told.
What a model wrote is kept in the item's `steps`. It is never put in a hop.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from . import exchange, review
from .audio import ENDING
from .llm import FAST, REASON, SKEPTIC, SPEECH, ModelFailed
from .names import spelled_right
from .rules.classify import LEVELS
from .rules.policy import AGENCIES
from .rules.router import full_text, is_danger
from .store import FIRST, active, add_hops, case_of, cases, change_item, content_hash, known_case, now_iso
from .worker import Result, Step, needs_listener, unchecked

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
SURE_ENOUGH = 0.5
MAX_TEXT = 12_000  # longer than this goes to a person, and is never cut without saying so


class Reason(BaseModel):
    why: Line
    quote: Line = Field(description="The exact words in the item that say so")


class Marking(BaseModel):
    level: Literal[tuple(LEVELS)]
    reasons: Annotated[list[Reason], Field(max_length=5)]


class Fact(BaseModel):
    what: Line
    quote: Line = Field(description="The exact words in the item that say so")


class Intake(BaseModel):
    danger: bool = Field(description="True if someone is being hurt, held, threatened, or may soon be, or if the words say that a wanted person is there now, while the sender writes")
    caseCode: str | None = Field(description="The code of the fugitive it is about, or null if it isn't clear")
    facts: Annotated[list[Fact], Field(max_length=8)]


class Finding(BaseModel):
    recommendation: Literal["act", "watch", "discard"]
    action: Line = Field(description="One thing a person should do next")
    confidence: float = Field(ge=0, le=1)
    reasons: Annotated[list[Line], Field(max_length=5)]


class Objections(BaseModel):
    agrees: bool = Field(description="False if a careful person should not act on this yet")
    objections: Annotated[list[Line], Field(max_length=5)]


class Plan(BaseModel):
    needs: Annotated[list[Literal[tuple(AGENCIES)]], Field(max_length=4, description="Only those who have to act or know")]
    headline: Line = Field(description="The full report in one sentence")
    tearline: Line = Field(description="A version for people who are not cleared: what they need to act, and nothing about who said it or how we know")


class TooLong(ModelFailed):
    """Another try can't help."""


def _words(text: str) -> str:
    return " ".join(text.casefold().split())


def _person(step: str, says: str, e: Exception) -> Result:
    return Result([(step, "officer", "alert" if step == "intake" else "hold", says)], None, "waiting", {"model": None, "error": str(e)}, stuck=says.partition(".")[0], again=not isinstance(e, TooLong))


async def transcriber(db, item: dict, llm) -> Result:
    """Turns a recording into words, and decides nothing. The rules in worker.mark read the words next, as for any tip."""
    if not await active(db, item["id"]):
        return Result(status="inactive")  # reset while it was being sent. Don't pay for it
    audio = await db.audio.get(item["blob"]) if db.audio else None
    if not audio:
        return needs_listener({"model": None, "error": "the recording is missing"})
    try:
        heard, model = await llm.hear(SPEECH, audio, item["mime"], ENDING[item["mime"]])
        if not (text := heard.text.strip()):
            raise ModelFailed("no words")
    except ModelFailed as e:
        return needs_listener({"model": None, "error": str(e)}, again=True)
    letters: dict[str | None, str] = {}  # a voice is a letter, whatever the model called it, and never a person

    def second(x: float) -> float:
        return round(max(0.0, min(x, item["seconds"])), 2) if x == x else 0.0
    said = [s for s in heard.segments or [] if s.text.strip()]
    segments = [{"speaker": letters.setdefault(s.speaker, chr(65 + min(len(letters), 25))), "from": second(s.start), "to": max(second(s.start), second(s.end)),
                 "text": s.text.strip(), "confidence": None} for s in said] or [{"speaker": "A", "from": 0.0, "to": item["seconds"], "text": text, "confidence": None}]
    transcript = {"status": "ready", "language": heard.language, "seconds": item["seconds"], "text": text, "segments": segments}
    changes = {"text": text, "transcript": transcript, "language": heard.language, "contentHash": content_hash(None, text)}
    if is_danger(text):
        changes["rank"] = item["arrival"] - FIRST
    return Result([("transcriber", "router", "result", f"Transcript ready. Lines: {len(segments)}. Voices: {len({s['speaker'] for s in segments})}")], "mark",
                  record={"model": model}, changes=changes)


MEANS = {
    "Unclassified": "Anyone may know it. No wanted person, no case, and no police plans in it. Also questions from the public, thanks, and office matters",
    "Sensitive": "It is about a wanted person, or everyday police work, such as patrols and checkpoints. This is the right level for ordinary tips, sightings, rumors, and for papers "
                 "with a wanted person's name on them. Those come from people who came forward by themselves: a clerk, a neighbor, a caller, someone who heard a story",
    "Secret": "Someone could be hurt, or a planned operation could fail, if it got out: where a witness or another person under protection is, someone held against their will, "
              "a raid or an arrest before it happens. Also any record of a bank account or a payment abroad, because the bank gave it in confidence",
    "Top Secret": "It gives away that the police have a secret way of knowing: someone inside a group who reports to the police, an officer under a false name, "
                  "or a hidden microphone, camera, or read message. The writer may be that person: someone who is with the group now, is trusted by it, and tells us its plans",
}


async def classify(db, item: dict, llm) -> Result:
    """Judges how secret the item is. Code decides: the mark can go up because of real words in the item, and never down."""
    ruled, text = item["mark"]["level"], full_text(item["subject"], item["text"])  # of a recording, the transcript. Never the draft
    record = item["steps"].get("classify")
    if not record:
        try:
            if len(text) > MAX_TEXT:
                raise ModelFailed("too long for the agents")
            a, model = await llm.ask(
                FAST, "You decide how secret one item for a manhunt network is. Ask in this order, and stop at the first yes. "
                "1. Does it give away a secret way of knowing? Top Secret. 2. Could someone be hurt, or a planned operation fail, if it got out? Secret. "
                "3. Is it about a wanted person or police work? Sensitive. 4. Otherwise Unclassified. "
                "Judge what the words give away, also when they don't say it outright. But go by what is there: don't imagine a secret source behind an ordinary tip. "
                "Give the exact words that decided it, copied letter by letter.",
                {"channel": item["channel"], "from": item["from"], "subject": item["subject"], "text": item["text"], "levels": MEANS}, Marking)
            here = _words(text)
            reasons = [r.model_dump() for r in a.reasons if _words(r.quote) in here]
            record = {"model": model, "level": a.level, "reasons": reasons, "dropped": len(a.reasons) - len(reasons), "ruled": ruled,
                      "raised": bool(reasons) and LEVELS.index(a.level) > LEVELS.index(ruled)}
        except ModelFailed as e:
            record = unchecked(item, str(e)).record

        # Kept before anything is said. If this worker dies now, the next one says the same, and doesn't ask the model for another opinion.
        def keep(d: dict) -> None:
            nonlocal record
            record = d["steps"].setdefault("classify", {"at": now_iso(), **record})
        await change_item(db, item["id"], keep)
    if "error" in record:
        return unchecked(item, record["error"])
    changes, final = {}, record["level"] if record["raised"] else ruled
    if record["raised"]:
        changes["mark"] = {"level": final, "why": ["The classification agent found more to protect"], "confirm": LEVELS.index(final) >= 2, "confirmedBy": None}
    says = "Raised by the agent" if record["raised"] else "The agent agrees" if record["level"] == ruled else "The rules' mark stands"
    return Result([("classify", "router", "mark", f"{final}. {says}"), ("router", "intake", "read", "Fact Finder reads it")], "intake", record=record, changes=changes)


async def intake(db, item: dict, llm) -> Result:
    text = full_text(item["subject"], item["text"])
    try:
        if len(text) > MAX_TEXT:
            raise TooLong("too long for the agents")
        a, model = await llm.ask(
            FAST, "You read one tip for a manhunt network. Take out the facts that could help to find a fugitive, each with the exact words that say so. "
            "Say which fugitive it is about, and whether a duty officer must be woken for it now. There are two reasons to wake one. "
            "1. Someone is being hurt, held, or threatened, or may soon be. It is often only hinted at. When in doubt about this one, say danger. "
            "2. The wanted person is still there while the sender writes: \"he is at my counter\", \"I can see her\". "
            "A sighting in the past tense is not danger, even without a time and with a place: \"I saw him at the station\" can wait. "
            "Nor is where someone lives, what they drive, or danger that is over. Being wanted is not danger by itself.",
            {"channel": item["channel"], "text": text, "fugitives": [{"code": c["code"], "name": c["n"], "aka": c["aka"], "car": c["car"]} for c in await cases(db)]}, Intake)
    except ModelFailed as e:
        return _person("intake", "A tip could not be checked for danger. A person has to read it now", e)
    here = _words(text)
    facts = [f.model_dump() for f in a.facts if _words(f.quote) in here]  # a quote that isn't there is an invention
    case_id = item["caseId"] or await known_case(db, a.caseCode)
    hops = []
    if a.danger and not item["route"]["alert"]:
        hops.append(("intake", "officer", "alert", "Danger that the word list missed. The duty officer is awake"))
    go_on = bool(case_id and facts)
    hops.append(("intake", "case" if go_on else "vault", "result", f"Facts with a quote: {len(facts)}. {'Case ' + case_id if case_id else 'No case fits'}"))
    record = {"model": model, "danger": a.danger, "facts": facts, "dropped": len(a.facts) - len(facts)}
    return Result(hops, "case" if go_on else None, "read" if go_on else "done", record, {"caseId": case_id})


async def _evidence(db, item: dict) -> dict:
    c = await case_of(db, item["caseId"])
    return {"fugitive": {k: c[k] for k in ("n", "aka", "for", "city", "seen", "ht", "hair", "eyes", "marks", "car", "story", "trail")},
            "tip": {"receivedAt": item["receivedAt"], "channel": item["channel"], "facts": item["steps"]["intake"]["facts"]}}


LEARN = "earlierDecisions shows what people decided about other tips: learn from it how careful to be. It says nothing about whether this tip is true. "


async def case(db, item: dict, llm) -> Result:
    old, learned = item["steps"].get("case") or {}, await review.lessons(db)
    second = bool(item.get("rounds")) and "recommendation" in old
    try:
        a, model = await llm.ask(REASON, "You work one fugitive's case. Compare the new facts with what is known: place, time, looks, car, habits. "
                                 "Recommend act, watch, or discard. An innocent person may be hurt by a wrong match, so say how sure you are. " + LEARN
                                 + ("You recommended something before, and a skeptic had the doubts below. Think again. Change it if they are right, and keep it if they are not." if second else ""),
                                 {**await _evidence(db, item), "earlierDecisions": learned}
                                 | ({"before": {k: old[k] for k in ("recommendation", "action")}, "doubts": item["steps"]["skeptic"]["objections"]} if second else {}), Finding)
    except ModelFailed as e:
        return _person("case", "The case agent has no answer. A person has to decide", e)
    record = {"model": model, **a.model_dump(), "learnedFrom": len(learned)} | ({"before": {k: old[k] for k in ("recommendation", "action")}} if second else {})
    if a.recommendation == "discard":
        return Result([("case", "vault", "result", "Doesn't fit the case. Filed")], None, "done", record)
    if a.confidence < SURE_ENOUGH:
        return Result([("case", "officer", "hold", "Too unsure to go on. A person has to decide")], None, "waiting", record, stuck="The case agent is too unsure")
    return Result([("case", "skeptic", "ask", "A recommendation to check")], "skeptic", "read", record)


async def skeptic(db, item: dict, llm) -> Result:
    found, learned = item["steps"]["case"], await review.lessons(db)
    try:  # It sees the evidence and the recommendation, but not the reasons, or it might just repeat them.
        a, model = await llm.ask(SKEPTIC, "You are the skeptic. Someone recommends the step below. Look for what is wrong with it: a detail that contradicts "
                                 "what is known, a time or place that can't be right, a source with a motive, or so little detail that it fits many people. "
                                 "To act means that officers go and check. It is not an arrest, and a tip is never proof, so missing proof is no reason to disagree. "
                                 "Disagree if something contradicts the match, or if fewer than two distinctive details support it. List real doubts either way. " + LEARN,
                                 {**await _evidence(db, item), "earlierDecisions": learned, "recommended": {k: found[k] for k in ("recommendation", "action")}}, Objections)
    except ModelFailed as e:
        return _person("skeptic", "Nobody has checked this recommendation. A person has to decide", e)
    record = {"model": model, **a.model_dump(), "learnedFrom": len(learned)}
    if not a.agrees and not item.get("rounds"):  # the two of them try to settle it first, once
        return Result([("skeptic", "case", "ask", "The skeptic disagrees. The case agent thinks again")], "case", "read", record, {"rounds": 1})
    if not a.agrees:
        return Result([("skeptic", "officer", "hold", "The skeptic still disagrees. A person has to decide")], None, "waiting", record, stuck="The skeptic and the case agent disagree")
    return Result([("skeptic", "liaison", "ok", "No strong objection")], "liaison", "read", record)


async def liaison(db, item: dict, llm) -> Result:
    c, found, facts = await case_of(db, item["caseId"]), item["steps"]["case"], item["steps"]["intake"]["facts"]
    try:
        a, model = await llm.ask(REASON, "You are the FBI's liaison. Say which other agencies need this, and write it for them. "
                                 "Use the fugitive's full name. The CIA only gets foreign matters.",
                                 {**await _evidence(db, item), "recommended": {k: found[k] for k in ("recommendation", "action")},
                                  "agencies": {k: v["name"] for k, v in AGENCIES.items() if k != "fbi"}}, Plan)
    except ModelFailed as e:
        return _person("liaison", "Nobody has written this up for the other agencies. A person has to do it", e)
    needs = [n for n in dict.fromkeys(a.needs) if n != "fbi"]
    packet = {"name": c["n"], "headline": spelled_right(a.headline, c["n"]), "tearline": spelled_right(a.tearline, c["n"]), "source": item["contact"] or "", "level": item["mark"]["level"], "origin": "fbi",
              "foreign": item["from"] == "stations", "danger": item["route"]["alert"] or item["steps"]["intake"]["danger"], "usPerson": True,
              "originatorControl": False, "consent": False, "sourced": bool(facts), "needs": needs, "needsName": needs}
    await add_hops(db, item["id"], item["caseId"], "liaison:ask", [("liaison", "exchange", "ask", f"Agencies that may need this: {len(needs)}")])
    decided = [await exchange.share(db, item["id"], item["caseId"], packet, to) for to in needs]
    record = {"model": model, **a.model_dump(), "decided": [{k: d[k] for k in ("to", "verdict", "rule", "human")} for d in decided]}
    # A release that waits has set the status already, and the officer may even have answered.
    held, asked = any(d["verdict"] == "hold" for d in decided), any(d["human"] != "none" for d in decided)
    return Result([], None, "waiting" if held else None if asked else "done", record)


AGENTS: dict[str, Step] = {"transcriber": transcriber, "classify": classify, "intake": intake, "case": case, "skeptic": skeptic, "liaison": liaison}
