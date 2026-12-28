"""How much one sender may send. Nobody signs in, so a sender is an address. A script with many addresses gets past this: the daily limits, in store.py, are what cap the cost."""
from starlette.responses import JSONResponse

from .audio import Senders

TIPS = ((5, 60), (30, 3600))  # so many, in so many seconds
CHANGES = ((30, 60),)


class SenderLimit:
    """Refuses before the body is read, and before the passcode is looked at, so that guessing it is slow too. Reading is not limited."""

    def __init__(self, app, tips=TIPS, changes=CHANGES):
        self.app = app
        self.tips, self.changes = ([Senders(n, window) for n, window in rules] for rules in (tips, changes))

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            tip = scope["method"] == "POST" and scope["path"] == "/api/items"
            said = dict(scope["headers"]).get(b"x-forwarded-for", b"").decode("latin-1")  # of several, the last: Azure's
            who = Senders.who(said, (scope.get("client") or ("",))[0])
            for limit in self.tips if tip else self.changes:
                if not limit.allow(who):
                    says = "Too many tips from you. Try again later" if tip else "Too many requests from you. Try again in a minute"
                    return await JSONResponse({"detail": says}, 429, {"Retry-After": str(int(limit.window))})(scope, receive, send)
        await self.app(scope, receive, send)
