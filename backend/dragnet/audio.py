"""Checks a recording before it is kept: what it really is, how long it is, and how many one sender may send."""
import asyncio
import ipaddress
import math
import os
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

from .measure import LONGEST

MAX_BYTES = 5_000_000
# What a browser may call it: the type we keep, and what the library that measures it calls it.
KINDS = {"audio/webm": ("audio/webm", "matroska"), "audio/mp4": ("audio/mp4", "mp4"), "audio/x-m4a": ("audio/mp4", "mp4"), "audio/ogg": ("audio/ogg", "ogg"),
         "audio/wav": ("audio/wav", "wav"), "audio/x-wav": ("audio/wav", "wav"), "audio/wave": ("audio/wav", "wav"), "audio/mpeg": ("audio/mpeg", "mp3"), "audio/mp3": ("audio/mpeg", "mp3")}
ENDING = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav", "audio/mpeg": "mp3"}
_gate = asyncio.Semaphore(2)  # the API has a quarter of a processor


class TooLong(Exception): ...
class Unreadable(Exception): ...


def _really(data: bytes) -> str | None:
    if data.startswith(b"\x1aE\xdf\xa3"):
        return "matroska"
    if data[4:8] == b"ftyp":
        return "mp4"
    if data.startswith(b"OggS"):
        return "ogg"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    if data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return "mp3"
    return None


def _measure(data: bytes, kind: str) -> float:
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "LD_LIBRARY_PATH") if k in os.environ}
    try:
        r = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("measure.py")), kind], input=data, capture_output=True, timeout=20, env=env)
        long = float(r.stdout) if r.returncode == 0 else 0.0
    except (subprocess.TimeoutExpired, ValueError):
        long = 0.0
    return long if math.isfinite(long) else 0.0


async def check(data: bytes, said: str) -> tuple[str, float]:
    """The type to keep, and the seconds. The sender's word is not enough for either."""
    mime, kind = KINDS.get(said.partition(";")[0].strip().lower(), (None, None))
    if not kind or _really(data) != kind:
        raise Unreadable
    async with _gate:
        long = await asyncio.to_thread(_measure, data, kind)
    if long <= 0:
        raise Unreadable
    if long > LONGEST:
        raise TooLong
    return mime, round(long, 1)


class Senders:
    """How much each sender may send in a while: here recordings in an hour, and in limits.py the rest. Kept in memory only, so that nobody's address is ever stored.

    Each copy of the API counts for itself. The limit for the day, in store.py, is the one that caps the cost.
    """

    def __init__(self, limit: int = 10, window: float = 3600):
        self.limit, self.window, self.seen = limit, window, {}

    @staticmethod
    def who(forwarded: str | None, host: str) -> str:
        # Azure adds the real address at the end. Anything before it was written by the sender.
        said = (forwarded or host).rpartition(",")[2].strip()
        try:
            a = ipaddress.ip_address(said)
        except ValueError:
            return said[:60]
        return str(ipaddress.ip_network((a, 64), strict=False)) if a.version == 6 else str(a)  # one home has a whole /64

    def allow(self, who: str) -> bool:
        now = time.monotonic()
        if len(self.seen) > 5000:
            self.seen = {k: q for k, q in self.seen.items() if q[-1] > now - self.window}
        q = self.seen.setdefault(who, deque())
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True
