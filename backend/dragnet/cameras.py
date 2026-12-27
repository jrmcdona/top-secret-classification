"""What the cameras near an address saw. The cameras are simulated: code picks the still, and the same tip always gets the same one.

The comparison is real: the agent Face Match compares the still with the known good photo of the person. See agents.py.
Every picture is one of our own 3D renders of people who don't exist. No photo can get in: a picture is found by a case's number, never by an address from a tip.
"""
import hashlib
import logging
import os

from . import texting

log = logging.getLogger("dragnet.cameras")
STRONG = 80  # below this it is too weak to count
TWENTY = 20  # only they have a still. Someone added later has none yet, so there is no check
# The addresses of the demo tips, in frontend/room/tips.js. There the still shows the person. A test keeps the two the same.
DEMO = {
    "DN-401": "4410 Quarry Road", "DN-408": "Tulpkade 26", "DN-415": "18 Coral Quay", "DN-422": "212 Rue",
    "DN-429": "77 Mill Hollow Lane", "DN-436": "905 Grain Elevator Road", "DN-443": "3308 Palomar Terrace", "DN-450": "60 Dock Road",
    "DN-457": "141 Foundry Lane", "DN-464": "1218 Lantern Street", "DN-471": "88 Orchid Row", "DN-478": "530 Chapel Street",
    "DN-485": "2700 Salt Flat Road", "DN-492": "4100 Lakeshore Plaza", "DN-499": "16 Larch Creek Road", "DN-506": "9 Pearl Causeway",
    "DN-513": "6015 Mesquite Loop", "DN-520": "340 Pine Ridge Road", "DN-527": "Calle Jacaranda 114", "DN-534": "Lindenhofgasse 31",
}


def look(item: dict, c: dict | None, danger: bool = False) -> dict | None:
    """None: no check. Never when someone may be in danger, because that can't wait for anything."""
    try:
        if not c or c["id"] > TWENTY or danger or (item["route"] or {}).get("alert") or not (near := texting.address(item)):
            return None
        n = int(hashlib.sha256(f"{c['code']}|{near.casefold()}".encode()).hexdigest(), 16)
        count = 2 + n % 3
        if near.casefold() == DEMO.get(c["code"], "").casefold():
            who = c["id"]
        else:  # somebody else walked by, or nobody
            who = 1 + (c["id"] + n // 11 % (TWENTY - 1)) % TWENTY if n // 13 % 2 else None
        return {"near": near, "count": count, "camera": 1 + n // 7 % count if who else None, "who": who}
    except Exception:  # it is a show. It must never stop a tip
        log.exception("the camera check failed")
        return None


def picture(who: int, name: str) -> str:
    """name: face, the known good photo, or still."""
    return f"{os.environ.get('IMAGES_URL', '').rstrip('/')}/{who}/{name}.jpg"


def ask(c: dict) -> tuple[str, str, str, str]:
    """The address is the tipper's own words, so it isn't in here."""
    return ("intake", "cameras", "ask", f"Checking {c['count']} cameras near the address")


def answer(c: dict) -> tuple[str, str, str, str]:
    says = f"No match on {c['count']} cameras" if c["score"] is None else f"Camera {c['camera']}: {c['score']}% match{'' if c['score'] >= STRONG else '. Too weak to count'}"
    return ("cameras", "case", "result", says)


def evidence(c: dict | None) -> dict:
    if not c:
        return {}
    return {"cameraCheck": {"cameras": c["count"], "match": c["score"] and {"camera": c["camera"], "percent": c["score"], "strong": c["score"] >= STRONG}}}
