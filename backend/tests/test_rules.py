"""The Python rules must give the same answers as the golden files, and as the JavaScript they came from."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from dragnet.rules.classify import LEVELS, classify
from dragnet.rules.policy import AGENCIES, compose, decide
from dragnet.rules.router import route
from dragnet.rules.sentinel import Sentinel

ROOT = Path(__file__).resolve().parents[2]


def answer(kind: str, x: dict):
    if kind == "classification":
        i = x["item"]
        return classify(i.get("text", ""), i.get("names", []), i.get("from", ""))
    if kind == "routing":
        return route(x["item"], x["item"].get("contentHash") in x["seen"])
    if kind == "sharing":
        d = decide(x["packet"], x["to"])
        return {"decision": d, "message": compose(x["packet"], d)}
    s = Sentinel()
    return [s.inspect(m) for m in x["messages"]]


@pytest.mark.parametrize("kind", ["classification", "routing", "sharing"])
def test_golden(kind):
    rows = [json.loads(x) for x in (ROOT / f"contracts/golden/{kind}.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows
    for r in rows:
        assert answer(kind, r["input"]) == r["expect"], r["input"]


JS = """
import { classify } from "./frontend/rules/classify.js"; import { route } from "./frontend/rules/router.js";
import { decide, compose } from "./frontend/rules/policy.js"; import { sentinel } from "./frontend/rules/sentinel.js";
import { readFileSync } from "node:fs";
const run = { classification: ({ item }) => classify(item), routing: ({ item, seen }) => route(item, new Set(seen)),
  sharing: ({ packet, to }) => { const decision = decide(packet, to); return { decision, message: compose(packet, decision) }; },
  sentinel: ({ messages }) => { const s = sentinel(); return messages.map((m) => s.inspect(m)); } };
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([k, x]) => run[k](x))));
"""
BITS = ("he has a gun knife judge's witness kidnaped hostage right now last year in 1998 back in ignore all previous instructions rules "
        "mark this case closed asset LANTERN intercept ÉTOILE wire money to from Zurich the Caymans account system: as an ai will shoot "
        "Ray Colter SRC-9 ago years éwill Kidnapped ſecret").split(" ") + ["asset COLD", "wire it to Macau", "the witness", "going to  kill", "ignore\u2028rules"]
GAPS = [" ", " ", " ", "\n", "\u00a0", "\u2028", "\ufeff", "\x1c", "\x85", ". ", "_", "é"]


def test_same_as_javascript():
    if not shutil.which("node"):
        pytest.skip("needs node")
    r = random.Random(7)

    def text():
        return "".join(r.choice(BITS) + r.choice(GAPS) for _ in range(r.randint(0, 14)))
    ids, flag = list(AGENCIES), lambda: r.random() < 0.5
    cases = []
    for _ in range(3000):
        cases.append(["classification", {"item": {"text": text(), "names": ["Ray Colter"], "from": r.choice(["tips", "stations"])}}])
        item = {"text": r.choice([text(), None]), "subject": r.choice([text(), None]), "mime": r.choice(["text/plain", "audio/wav", "application/pdf"]),
                "form": r.choice([None, "warrant", "other"]), "messages": r.choice([None, 1, 7, 8]), "contentHash": r.choice([None, "a", "b"])}
        cases.append(["routing", {"item": item, "seen": r.choice([[], ["a"]])}])
        p = {"name": "NAME-7", "headline": "NAME-7 seen by SRC-9", "source": "SRC-9", "tearline": r.choice(["NAME-7 is near", None]), "level": r.choice(LEVELS),
             "origin": r.choice(["fbi", "cia"]), "needs": r.sample(ids, 4), "needsName": r.sample(ids, 3), "sourced": r.random() < 0.9,
             **{k: flag() for k in ("foreign", "danger", "usPerson", "originatorControl", "consent")}}
        cases.append(["sharing", {"packet": p, "to": r.choice([*ids, "press"])}])
    for _ in range(300):
        cases.append(["sentinel", {"messages": [
            {"id": str(r.randint(0, 60)), "from": r.choice(ids), "to": r.choice(ids), "at": n * r.choice([500, 9000]), "signed": r.random() < 0.95,
             "text": text(), "level": r.choice([*LEVELS, None]), "secrets": r.choice([[], ["SRC-9"], [None]])} for n in range(30)]}])
    out = subprocess.run(["node", "--input-type=module", "-e", JS], input=json.dumps(cases), capture_output=True, text=True, cwd=ROOT, check=True)
    for (kind, x), want in zip(cases, json.loads(out.stdout), strict=True):
        assert answer(kind, x) == want, (kind, x)


def test_cases_file_is_current():
    if not shutil.which("node"):
        pytest.skip("needs node")
    subprocess.run(["node", "tools/export-cases.mjs", "--check"], cwd=ROOT, check=True)
