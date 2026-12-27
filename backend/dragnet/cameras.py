"""The camera check, for the demo. Simulated: plain code, no model, no camera, and no picture of anyone real.

When a tip fits a case and has a street address, code makes up what the cameras near it would show. The same tip always gets the same answer.
The case agent and the skeptic see it as one more piece of evidence. It decides nothing.
"""
import hashlib
import logging

from . import texting

log = logging.getLogger("dragnet.cameras")
STRONG = 80  # below this it is too weak to count
# The addresses of the demo tips, in frontend/room/tips.js. They get a strong match. A test keeps the two the same.
DEMO = {
    "DN-401": "4410 Quarry Road", "DN-408": "Tulpkade 26", "DN-415": "18 Coral Quay", "DN-422": "212 Rue",
    "DN-429": "77 Mill Hollow Lane", "DN-436": "905 Grain Elevator Road", "DN-443": "3308 Palomar Terrace", "DN-450": "60 Dock Road",
    "DN-457": "141 Foundry Lane", "DN-464": "1218 Lantern Street", "DN-471": "88 Orchid Row", "DN-478": "530 Chapel Street",
    "DN-485": "2700 Salt Flat Road", "DN-492": "4100 Lakeshore Plaza", "DN-499": "16 Larch Creek Road", "DN-506": "9 Pearl Causeway",
    "DN-513": "6015 Mesquite Loop", "DN-520": "340 Pine Ridge Road", "DN-527": "Calle Jacaranda 114", "DN-534": "Lindenhofgasse 31",
}


def check(item: dict, case_id: str | None, danger: bool = False) -> dict | None:
    """None: no check. Never when someone may be in danger, because that can't wait for anything."""
    try:
        if not case_id or danger or (item["route"] or {}).get("alert") or not (near := texting.address(item)):
            return None
        n = int(hashlib.sha256(f"{case_id}|{near.casefold()}".encode()).hexdigest(), 16)
        count = 2 + n % 3
        found = {"near": near, "count": count, "camera": 1 + n // 7 % count}
        if near.casefold() == DEMO.get(case_id, "").casefold():
            return {**found, "score": 88 + n // 11 % 9}
        return {**found, "score": 41 + n // 11 % 19} if n // 13 % 2 else {**found, "camera": None, "score": None}
    except Exception:  # it is a show. It must never stop a tip
        log.exception("the camera check failed")
        return None


def hops(c: dict) -> list[tuple[str, str, str, str]]:
    """The address is the tipper's own words, so it isn't in here."""
    says = f"No match on {c['count']} cameras" if c["score"] is None else f"Camera {c['camera']}: {c['score']}% match{'' if c['score'] >= STRONG else '. Too weak to count'}"
    return [("intake", "cameras", "ask", f"Checking {c['count']} cameras near the address"), ("cameras", "case", "result", says)]


def evidence(c: dict | None) -> dict:
    if not c:
        return {}
    return {"cameraCheck": {"cameras": c["count"], "match": c["score"] and {"camera": c["camera"], "percent": c["score"], "strong": c["score"] >= STRONG}}}
