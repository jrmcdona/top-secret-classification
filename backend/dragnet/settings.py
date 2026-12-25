"""Settings come from environment variables only. No key is ever written into a file."""
import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    database_url: str = field(repr=False)
    supabase_url: str | None = None
    dev_token: str | None = field(default=None, repr=False)
    cors_origins: tuple[str, ...] = ()
    run_worker: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ
        s = cls(
            database_url=e["DATABASE_URL"],
            supabase_url=(e.get("SUPABASE_URL") or "").rstrip("/") or None,
            dev_token=e.get("DEV_OFFICER_TOKEN") or None,
            cors_origins=tuple(o.strip() for o in e.get("CORS_ORIGINS", "").split(",") if o.strip()),
            run_worker=e.get("RUN_WORKER", "true").lower() == "true",
        )
        if s.dev_token and s.supabase_url:
            raise RuntimeError("DEV_OFFICER_TOKEN is for local use. Don't set it together with SUPABASE_URL")
        return s
