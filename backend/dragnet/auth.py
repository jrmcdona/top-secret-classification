"""Nobody signs in: this is an open demo, and the project's owner chose that. Only setting everyone loose and deleting everything for good
need the passcode, from Key Vault. A reset doesn't: the owner wants the button in the control center to just work, and it deletes nothing.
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