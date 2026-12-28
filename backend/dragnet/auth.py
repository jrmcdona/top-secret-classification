"""Nobody signs in: this is an open demo, and the project's owner chose that. Only what undoes everyone's work needs the passcode, from Key Vault:
a reset, setting everyone loose, and deleting everything for good.
Enough for invented people, not for real ones."""
import secrets

from fastapi import HTTPException, Request

NAME = "release officer"  # recorded beside a decision


async def officer(request: Request) -> str:
    scheme, _, given = request.headers.get("authorization", "").partition(" ")
    wanted = request.app.state.passcode
    if wanted and scheme.lower() == "bearer" and secrets.compare_digest(given.strip().encode(), wanted.encode()):
        return NAME
    raise HTTPException(401, "This needs the passcode", headers={"WWW-Authenticate": "Bearer"})