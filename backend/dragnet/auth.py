"""Who is asking. In production, a Supabase Auth token whose app_metadata.role is release_officer.

Anyone can sign up to a Supabase project, so being signed in isn't enough. Only an admin can set app_metadata.
"""
import secrets
from functools import cached_property

import jwt
from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from .settings import Settings

ROLE = "release_officer"


class Auth:
    def __init__(self, settings: Settings):
        self.s = settings

    @cached_property
    def keys(self) -> jwt.PyJWKClient:
        return jwt.PyJWKClient(f"{self.s.supabase_url}/auth/v1/.well-known/jwks.json", timeout=5)

    def _claims(self, token: str) -> dict:
        key = self.keys.get_signing_key_from_jwt(token).key
        return jwt.decode(token, key, algorithms=["ES256", "RS256"], audience="authenticated",
                          issuer=f"{self.s.supabase_url}/auth/v1", options={"require": ["exp", "sub"]})

    async def officer(self, token: str | None) -> str:
        """The name to record beside a decision."""
        no = HTTPException(401, "Sign in first", headers={"WWW-Authenticate": "Bearer"})
        if not token:
            raise no
        if self.s.dev_token:
            if secrets.compare_digest(token.encode(), self.s.dev_token.encode()):
                return "local officer"
            raise no
        if not self.s.supabase_url:
            raise no
        try:
            claims = await run_in_threadpool(self._claims, token)
        except jwt.PyJWKClientConnectionError:
            raise HTTPException(503, "Sign-in can't be checked right now")
        except jwt.PyJWTError:
            raise no
        if (claims.get("app_metadata") or {}).get("role") != ROLE:
            raise HTTPException(403, "Only a release officer can do this")
        return claims.get("email") or claims["sub"]


async def officer(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return await request.app.state.auth.officer(token.strip() if scheme.lower() == "bearer" else None)
