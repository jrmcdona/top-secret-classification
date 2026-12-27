"""The eight agents. Each runs in a container of its own: python -m dragnet intake

A model suggests here, and code decides: which case it is, whether a quote is real, what happens next, and who is told.
What a model wrote is kept in the item's `steps`. It is never put in a hop.
"""
import logging
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from . import cameras as cctv, exchange, people, prompts, review, texting
from .abroad import abroad
from .audio import ENDING
from .llm import FACES, FAST, REASON, SKEPTIC, SPEECH, ModelFailed
from .names import half_heard, spelled_right, spellings
from .rules.classify import LEVELS
from .rules.policy import AGENCIES
from .rules.router import is_danger
from .store import FIRST, active, add_hops, case_of, cases, change_item, content_hash, known_case, now_iso
from .worker import Result, Step, needs_listener, unchecked

log = logging.getLogger("dragnet.agents")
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
    harm: bool = Field(default=True, description="False only if nobody is being hurt, held, or threatened, or may soon be. A wanted person who is there now is not harm by itself")
    caseCode: str | None = Field(description="The code of the fugitive it is about, or null if it isn't clear")
    facts: Annotated[list[Fact], Field(max_length=8)]


class Match(BaseModel):
    same: int = Field(ge=0, le=100, description="How likely it is that both show the same character")
    why: Line = Field(description="At most 20 words")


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
    item = texting.for_agents(item)
    ruled, text = item["mark"]["level"], texting.words(item)  # of a recording, the transcript. Never the draft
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
                {"channel": item["channel"], "from": item["from"], "subject": item["subject"], "text": texting.words({**item, "subject": None}), "levels": MEANS}, Marking)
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
    item = texting.for_agents(item)
    text = texting.words(item)
    try:
        if len(text) > MAX_TEXT:
            raise TooLong("too long for the agents")
        a, model = await llm.ask(
            FAST, "You read one tip for a manhunt network. Take out the facts that could help to find a fugitive, each with the exact words that say so. "
            "Say which fugitive it is about, and whether an officer must be woken for it now. There are two reasons to wake one. "
            "1. Someone is being hurt, held, or threatened, or may soon be. It is often only hinted at. When in doubt about this one, say danger. "
            "2. The wanted person is still there while the sender writes: \"he is at my counter\", \"I can see her\". "
            "A sighting in the past tense is not danger, even without a time and with a place: \"I saw him at the station\" can wait. "
            "Nor is where someone lives, what they drive, or danger that is over. Being wanted is not danger by itself.",
            {"channel": item["channel"], "text": text, "fugitives": [{"code": c["code"], "name": c["n"], "aka": c["aka"], "car": c["car"]} for c in await cases(db)]}
            | ({"conversation": item["thread"]} if texting.replies(item) else {}), Intake)
    except ModelFailed as e:
        return _person("intake", "A tip could not be checked for danger. A person has to read it now", e)
    here = _words(text)
    facts = [f.model_dump() for f in a.facts if _words(f.quote) in here]  # a quote that isn't there is an invention
    case_id = item["caseId"] or await known_case(db, a.caseCode)
    hops = []
    if a.danger and not item["route"]["alert"]:
        hops.append(("intake", "officer", "alert", "Danger that the word list missed. Local Authorities are alerted"))
    go_on = bool(case_id and facts)
    hops.append(("intake", "case" if go_on else "vault", "result", f"Facts with a quote: {len(facts)}. {'Case ' + case_id if case_id else 'No case fits'}"))
    record = {"model": model, "danger": a.danger, "harm": a.harm, "facts": facts, "dropped": len(a.facts) - len(facts)}
    if item.get("seconds"):  # if it fits no case, it may be because the name was heard wrong: then a part of anyone's name will do
        c = await case_of(db, case_id)
        record["nameUnclear"] = any(half_heard(text, [x["n"], *(x["aka"] or [])]) for x in ([c] if c else await cases(db)))
    if go_on and texting.may_ask(item, a.danger) and texting.wants_address(item, [n for x in await cases(db) for n in (x["n"], *(x["aka"] or []))]):
        hops.append(("intake", "contact", "ask", "A place, but no address. The tipper may know"))
        return Result(hops, "contact", "read", record, {"caseId": case_id, "then": "case"})
    seen = cctv.look(item, await case_of(db, case_id), a.danger) if go_on else None
    if seen and case_id == item["caseId"] and seen["near"] == (item.get("cameras") or {}).get("near"):  # a later round with the same address says nothing new
        seen = None
    if seen:
        hops.append(cctv.ask(seen))
    ask = not go_on and texting.may_ask({**item, "steps": {**item["steps"], "intake": record}})
    if ask:
        hops.append(("intake", "contact", "ask", "Something is missing. The tipper may know"))
    return Result(hops, "cameras" if seen else "case" if go_on else "contact" if ask else None, "read" if go_on else "done", record, {"caseId": case_id})


async def cameras(db, item: dict, llm) -> Result:
    """Face Match. Compares the known good photo with a still from a simulated camera. One detail for the others: it decides nothing, and a tip never stops here."""
    c, why = await case_of(db, item["caseId"]), "it broke"
    try:
        seen = cctv.look(texting.for_agents(item), c)
        if not seen:
            return Result(next="case", changes={"cameras": None})
        who = seen.pop("who")
        if not who:
            seen.update(score=None)
            return Result([cctv.answer(seen)], "case", record={"model": None}, changes={"cameras": seen})
        known, still = cctv.picture(c["id"], "face"), cctv.picture(who, "still")
        a, model = await llm.ask(FACES, prompts.FACES, {}, Match, pictures=(known, still))
        seen.update(score=a.same, why=a.why, known=known, still=still)
        return Result([cctv.answer(seen)], "case", record={"model": model, **a.model_dump()}, changes={"cameras": seen})
    except ModelFailed as e:
        why = str(e)
    except Exception:
        log.exception("Face Match failed")
    return Result([("cameras", "case", "result", "No answer. The tip goes on without it")], "case", record={"model": None, "error": why}, changes={"cameras": None})


def _or_ask(item: dict, step: str) -> tuple[list, str | None]:
    """While a person is asked to decide, the tipper gets a question too. Whichever comes first settles it."""
    return ([(step, "contact", "ask", "The tipper may know more")], "contact") if texting.may_ask(item) else ([], None)


async def _evidence(db, item: dict) -> dict:
    c = await case_of(db, item["caseId"])
    # Speech is misheard, so the agents hear from code whether the tipper has written the name out.
    spoken = {"spoken": True, "tipperWroteTheName": bool(spellings("\n".join(texting.replies(item)), [c["n"]]))} if item.get("seconds") else {}
    return {"fugitive": {k: c[k] for k in ("n", "aka", "for", "city", "seen", "ht", "hair", "eyes", "marks", "car", "story", "trail")},
            "tip": {"receivedAt": item["receivedAt"], "channel": item["channel"], "facts": item["steps"]["intake"]["facts"]} | spoken}


async def case(db, item: dict, llm) -> Result:
    old, learned = item["steps"].get("case") or {}, await review.lessons(db)
    second = bool(item.get("rounds")) and "recommendation" in old
    try:
        a, model = await llm.ask(REASON, prompts.CASE + (prompts.CAMERA if item.get("cameras") else "") + (prompts.SECOND if second else "") + prompts.LEARN + (prompts.SPOKEN if item.get("seconds") else "") + prompts.HOUSE,
                                 {**await _evidence(db, item), **cctv.evidence(item.get("cameras")), "earlierDecisions": learned}
                                 | ({"before": {k: old[k] for k in ("recommendation", "action")}, "doubts": item["steps"]["skeptic"]["objections"]} if second else {}), Finding,
                                 check=prompts.case_ok)
    except ModelFailed as e:
        return _person("case", "The case agent has no answer. A person has to decide", e)
    record = {"model": model, **a.model_dump(), "learnedFrom": len(learned)} | ({"before": {k: old[k] for k in ("recommendation", "action")}} if second else {})
    if a.recommendation == "discard" and texting.ask_name(item) and texting.may_ask(item):  # it may only be the name that doesn't fit
        return Result([("case", "contact", "ask", "The name may have been heard wrong. The tipper may know")], "contact", "done", record)
    if a.recommendation == "discard":
        return Result([("case", "vault", "result", "Doesn't fit the case. Filed")], None, "done", record)
    if a.confidence < SURE_ENOUGH:
        hop, following = _or_ask(item, "case")
        return Result([("case", "officer", "hold", "Too unsure to go on. A person has to decide"), *hop], following, "waiting", record, stuck="The case agent is too unsure")
    return Result([("case", "skeptic", "ask", "A recommendation to check")], "skeptic", "read", record)


async def skeptic(db, item: dict, llm) -> Result:
    found, learned = item["steps"]["case"], await review.lessons(db)
    try:  # It sees the evidence and the recommendation, but not the reasons, or it might just repeat them.
        a, model = await llm.ask(SKEPTIC, prompts.SKEPTIC + (prompts.CAMERA if item.get("cameras") else "") + prompts.LEARN + (prompts.SPOKEN if item.get("seconds") else "") + prompts.HOUSE,
                                 {**await _evidence(db, item), **cctv.evidence(item.get("cameras")), "earlierDecisions": learned, "recommended": {k: found[k] for k in ("recommendation", "action")}}, Objections,
                                 check=prompts.skeptic_ok)
    except ModelFailed as e:
        return _person("skeptic", "Nobody has checked this recommendation. A person has to decide", e)
    record = {"model": model, **a.model_dump(), "learnedFrom": len(learned)}
    if not a.agrees and not item.get("rounds"):  # the two of them try to settle it first, once
        return Result([("skeptic", "case", "ask", "The skeptic disagrees. The case agent thinks again")], "case", "read", record, {"rounds": 1})
    if not a.agrees:
        hop, following = _or_ask(item, "skeptic")
        return Result([("skeptic", "officer", "hold", "The skeptic still disagrees. A person has to decide"), *hop], following, "waiting", record, stuck="The skeptic and the case agent disagree")
    return Result([("skeptic", "liaison", "ok", "No strong objection")], "liaison", "read", record)


async def liaison(db, item: dict, llm) -> Result:
    c, found, facts = await case_of(db, item["caseId"]), item["steps"]["case"], item["steps"]["intake"]["facts"]
    try:
        a, model = await llm.ask(REASON, prompts.LIAISON + prompts.HOUSE,
                                 {**await _evidence(db, item), "recommended": {k: found[k] for k in ("recommendation", "action")},
                                  "agencies": {k: v["name"] for k, v in AGENCIES.items() if k != "fbi"}}, Plan,
                                 check=prompts.plan_ok(texting.words(item), item["contact"], c["n"]))
    except ModelFailed as e:
        return _person("liaison", "Nobody has written this up for the other agencies. A person has to do it", e)
    needs = [n for n in dict.fromkeys(a.needs) if n != "fbi"]
    if found["recommendation"] == "act" and "local" not in needs:
        needs.append("local")  # someone has to go there. The sharing rules still decide what they may read
    packet = {"name": c["n"], "headline": spelled_right(a.headline, c["n"]), "tearline": spelled_right(a.tearline, c["n"]), "source": item["contact"] or "", "level": item["mark"]["level"], "origin": "fbi",
              "foreign": item["from"] == "stations" or abroad(texting.words(item)), "danger": item["route"]["alert"] or item["steps"]["intake"]["danger"], "usPerson": True,
              "originatorControl": False, "consent": False, "sourced": bool(facts), "needs": needs, "needsName": needs}
    picked = ", ".join(AGENCIES[n]["name"] for n in needs) or "no other agency"
    await add_hops(db, item["id"], item["caseId"], "liaison:ask" + review.turn(item), [("liaison", "exchange", "ask", f"Liaison suggests: {picked}")])
    decided = [await exchange.share(db, item["id"], item["caseId"], packet, to, review.turn(item)) for to in needs]
    await people.close_in(db, item["id"])
    record = {"model": model, **a.model_dump(), "decided": [{k: d[k] for k in ("to", "verdict", "rule", "human", "before") if k in d} for d in decided]}
    # A release that waits has set the status already, and the officer may even have answered.
    held, asked = any(d["verdict"] == "hold" for d in decided), any(d["human"] != "none" for d in decided)
    status = "waiting" if held else None if asked else "done"
    if status is None and (item.get("replies") or any("before" in d for d in decided)):  # an earlier round may have left some of them waiting, or all of them decided
        status = "waiting" if await db.find("waiting", 1, partition=item["id"]) else "done"
    hop, following = _or_ask(item, "liaison") if found["recommendation"] == "watch" else ([], None)
    return Result(hop, following, status, record)


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] = Field(description="One short question, as a text message")
    about: Literal["who", "when", "where", "looks", "car", "company", "direction", "other"]


async def contact(db, item: dict, llm) -> Result:
    """Asks the tipper one thing. It sees only what the tipper said, and never the case file. Code checks the question before it goes out."""
    then = item.get("then")  # the case agent hasn't had its turn yet, and gets it whatever happens here
    if not texting.may_ask(item) or not await active(db, item["id"]):
        return Result(next=then)
    n = 1 + sum(m["from"] == "contact" for m in item["thread"])

    def send(question: str, record: dict) -> Result:
        return Result([("contact", item["from"], "ask", f"Question {n} of {texting.QUESTIONS}, by text")], then, record=record, wait=texting.ADDRESS_WAIT if then else 0,
                      changes={"thread": [*item["thread"], {"from": "contact", "text": question, "at": now_iso()}], "texting": "asked"})
    if texting.ask_name(item):
        return send(texting.NAME, {"model": None, "question": texting.NAME, "about": "who"})
    if place := texting.place_question(item) or (texting.ADDRESS if then else None):
        return send(place, {"model": None, "question": place, "about": "where"})
    seen = texting.for_agents(item)
    said, thread = texting.words(seen), seen["thread"]
    try:
        a, model = await llm.ask(FAST, prompts.CONTACT + prompts.HOUSE, {"tip": texting.words({**seen, "thread": []})[:MAX_TEXT], "conversation": thread, "missing": texting.missing(item)}, Question,
                                 check=prompts.question_ok(said, [m["text"] for m in thread if m["from"] == "contact"]))
    except ModelFailed as e:  # nobody waits for this. What was stuck is with the duty officer already
        return Result([("contact", "vault", "result", "No question was sent")], then, record={"model": None, "error": str(e)})
    return send(a.question, {"model": model, **a.model_dump()})


AGENTS: dict[str, Step] = {"transcriber": transcriber, "classify": classify, "intake": intake, "cameras": cameras, "case": case, "skeptic": skeptic, "liaison": liaison, "contact": contact}
