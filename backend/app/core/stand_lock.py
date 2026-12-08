"""Stand lock for a live show: demo scenarios and global admin changes need the presenter key.

Ordinary transfers, the per-case SOC workflow and every read stay open. A lock without a
configured key stays locked for everyone.
"""

import re
import secrets

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

HEADER = "x-presenter-key"
LOCKED_PATHS = re.compile(
    r"""(?x)
    /demo/autopilot(?:/|$)                 # scenario start, step, reset
    | ^/jury/autopilot/
    | /call-check/demo/                    # planted bank call
    | /trusted-contacts/simulator/         # simulated Telegram replies
    | /soc/recipients/[^/]+/flag$          # global admin changes below
    | /soc/approvals/
    | /soc/stoplist/
    | /admin/staff/
    """
)


class StandLock:
    def __init__(self, app: ASGIApp, key: str) -> None:
        self.app = app
        self.key = key.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] not in ("GET", "HEAD", "OPTIONS")
            and LOCKED_PATHS.search(scope["path"])
        ):
            given = dict(scope["headers"]).get(HEADER.encode(), b"")
            if not self.key or not secrets.compare_digest(given, self.key):
                await JSONResponse({"detail": "stand_locked"}, status_code=423)(
                    scope, receive, send
                )
                return
        await self.app(scope, receive, send)
