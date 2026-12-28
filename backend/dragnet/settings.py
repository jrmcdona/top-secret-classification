"""Settings come from environment variables only. No key is ever written into a file."""
import os
from dataclasses import dataclass, field

from . import limits
from .db import Cosmos, Memory
from .llm import Fake, Foundry
from .logs import Analytics, Here


@dataclass(frozen=True)
class Settings:
    cosmos_url: str | None = None
    ai_endpoint: str | None = None
    passcode: str | None = field(default=None, repr=False)
    images_url: str | None = None
    recordings_url: str | None = None
    logs_workspace: str | None = None
    cors_origins: tuple[str, ...] = ()
    run_worker: bool = True
    tips: tuple = limits.TIPS  # from one sender. Only a load test changes these
    changes: tuple = limits.CHANGES

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ
        s = cls(
            cosmos_url=e.get("COSMOS_URL") or None,
            ai_endpoint=e.get("AI_ENDPOINT") or None,
            passcode=e.get("OFFICER_PASSCODE") or None,
            images_url=(e.get("IMAGES_URL") or "").rstrip("/") or None,
            recordings_url=(e.get("RECORDINGS_URL") or "").rstrip("/") or None,
            logs_workspace=e.get("LOGS_WORKSPACE") or None,
            cors_origins=tuple(o.strip() for o in e.get("CORS_ORIGINS", "").split(",") if o.strip()),
            run_worker=e.get("RUN_WORKER", "true").lower() == "true",
        )
        # LOCAL has to be asked for, or a missing setting would quietly lose every tip.
        if e.get("LOCAL", "").lower() != "true":
            if not s.cosmos_url:
                raise RuntimeError("COSMOS_URL is needed. LOCAL=true runs without it, and saves nothing")
            if s.passcode and len(s.passcode) < 20:
                raise RuntimeError("OFFICER_PASSCODE needs at least 20 characters, because anyone may try to guess it")
        return s

    def database(self):
        return Cosmos(self.cosmos_url, recordings_url=self.recordings_url) if self.cosmos_url else Memory()

    def logs(self):
        """Where the System logs page reads. None: switched off."""
        return Analytics(self.logs_workspace) if self.logs_workspace else None if self.cosmos_url else Here()

    def models(self):
        return Foundry(self.ai_endpoint) if self.ai_endpoint else Fake()