"""What the API and the agents write in their logs, for the System logs page. From Log Analytics, or from memory on one machine.

Nobody signs in, so anyone may read this. Addresses, keys, and numbers that identify someone or something in Azure are taken out here.
"""
import asyncio
import hashlib
import logging
import re
import time
from collections import deque
from datetime import datetime, timezone

log = logging.getLogger("dragnet.logs")
MOST, LONGEST, FRESH = 500, 2000, 5  # lines, characters in one, and seconds between two questions to Azure, however many people watch
# Azure asks every few seconds whether the API is awake, and this page asks for the logs. Those lines would bury all others.
NOISE = ("/healthz", "/readyz", "/api/logs")
QUERY = f"""union isfuzzy=true
(ContainerAppConsoleLogs_CL | project t_at=TimeGenerated, t_app=ContainerAppName_s, t_source='app', t_kind=column_ifexists('Stream_s', ''), t_text=Log_s),
(ContainerAppSystemLogs_CL | project t_at=TimeGenerated, t_app=ContainerAppName_s, t_source='azure', t_kind=column_ifexists('Type_s', ''), t_text=strcat(column_ifexists('Reason_s', ''), '. ', Log_s))
| where t_app startswith 'dragnet-' and isnotempty(t_text)
| where {' and '.join(f"t_text !contains '{n}'" for n in NOISE)}
| order by t_at desc
| take {MOST}"""

HIDE = [(re.compile(p, re.I), r) for p, r in (
    (r"\bbearer\s+[\w.~+/=-]+", "Bearer [hidden]"),
    (r"\b((?:[\w-]*(?:token|key|secret|password|passcode|connectionstring|sig))[\"']?\s*[:=]\s*[\"']?)[^\s\"',;&)]+", r"\1[hidden]"),
    (r"\beyJ[\w-]+\.[\w.-]+", "[hidden]"),
    (r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[email]"),
    (r"\b[a-z][a-z0-9+.-]*://[^\s/\"'<>)]+", "[address]"),
    (r"\b[\w-]+(?:\.[\w-]+)*\.(?:azure\.com|azure\.net|azure\.ai|windows\.net|azurecontainerapps\.io|azurecr\.io)\b", "[address]"),
    (r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", "[id]"),
    (r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b", "[ip]"),
    (r"(?<![\w:])(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}(?![\w:])", "[ip]"),
    (r"(?<![\w:])[0-9a-f:]*::[0-9a-f:]*(?![\w:])", "[ip]"),
)]
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class NoLogs(Exception):
    """They can't be read now. The words are for the page."""


def hide(text: str) -> str:
    text = ANSI.sub("", text)[:LONGEST * 4]
    for p, r in HIDE:
        text = p.sub(r, text)
    return text if len(text) <= LONGEST else text[:LONGEST] + " …"


def level(text: str, kind: str = "") -> str:
    if re.search(r"\b(?:ERROR|CRITICAL|FATAL)\b|Traceback \(most recent|HTTP/[\d.]+\" 5\d\d", text) or kind.lower() == "error":
        return "error"
    if re.search(r"\bWARN(?:ING)?\b", text) or kind.lower() == "warning":
        return "warning"
    return "info"


def line(at: str, app: str, source: str, kind: str, text: str) -> dict:
    """One line as the page gets it. The id is made from the line, so that a page can tell which ones it already has."""
    app, text = app.removeprefix("dragnet-"), str(text).rstrip()
    return {"id": hashlib.sha256(f"{at}|{app}|{source}|{text}".encode()).hexdigest()[:16], "at": at, "app": app, "source": source, "level": level(text, kind), "text": hide(text)}


class Logs:
    """Asks at most once in FRESH seconds, and gives everyone the same answer."""

    def __init__(self):
        self.lock, self.at, self.kept, self.why = asyncio.Lock(), float("-inf"), [], None

    async def open(self) -> None: ...
    async def close(self) -> None: ...
    async def ask(self) -> list[dict]: raise NotImplementedError

    async def latest(self) -> list[dict]:
        async with self.lock:
            if time.monotonic() - self.at >= FRESH:
                try:
                    self.kept, self.why = await self.ask(), None
                except NoLogs as e:
                    self.why = str(e)
                except Exception as e:
                    log.warning("Log Analytics: %s", type(e).__name__)
                    self.why = "The logs can't be read right now"
                self.at = time.monotonic()
            if self.why:
                raise NoLogs(self.why)
            return self.kept


class Analytics(Logs):
    def __init__(self, workspace: str):
        super().__init__()
        self.url = f"https://api.loganalytics.azure.com/v1/workspaces/{workspace}/query"

    async def open(self) -> None:
        import aiohttp
        from azure.identity.aio import DefaultAzureCredential
        self.who = DefaultAzureCredential()
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20))

    async def close(self) -> None:
        await self.http.close()
        await self.who.close()

    async def ask(self) -> list[dict]:
        token = (await self.who.get_token("https://api.loganalytics.io/.default")).token
        async with self.http.post(self.url, json={"query": QUERY, "timespan": "P1D"}, headers={"authorization": f"Bearer {token}"}) as r:
            if r.status in (401, 403):
                raise NoLogs("The API may not read the logs yet. The project's owner has to allow it once: see backend/README.md")
            if r.status != 200:
                log.warning("Log Analytics: status %s", r.status)
                raise NoLogs("The logs can't be read right now")
            return rows(await r.json())


def rows(answer: dict) -> list[dict]:
    table = answer["tables"][0]
    names = [c["name"] for c in table["columns"]]
    found = [dict(zip(names, r)) for r in table["rows"]]
    return [line(r["t_at"], r["t_app"] or "", r["t_source"], r["t_kind"] or "", r["t_text"] or "") for r in found]


class Here:
    """On one machine, without Azure: what this process writes."""

    def __init__(self):
        self.raw, here = deque(maxlen=MOST), self

        class Catch(logging.Handler):
            def emit(self, r: logging.LogRecord) -> None:
                here.add("api", f"{r.levelname}: {r.getMessage()}", at=datetime.fromtimestamp(r.created, timezone.utc).isoformat())
        self.catch = Catch()

    async def open(self) -> None:
        for name in ("", "uvicorn.access"):  # uvicorn keeps its own to itself
            logging.getLogger(name).addHandler(self.catch)

    async def close(self) -> None:
        for name in ("", "uvicorn.access"):
            logging.getLogger(name).removeHandler(self.catch)

    def add(self, app: str, text: str, at: str | None = None, source: str = "app", kind: str = "") -> None:
        if not any(n in text for n in NOISE):
            self.raw.append((at or datetime.now(timezone.utc).isoformat(), f"dragnet-{app}", source, kind, text))

    async def latest(self) -> list[dict]:
        return [line(*r) for r in sorted(self.raw, key=lambda r: r[0], reverse=True)]
