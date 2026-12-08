"""BCC_STAND_LOCK: demo scenarios and global admin changes need the presenter key."""

import re

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from starlette.responses import PlainTextResponse
from starlette.types import Receive, Scope, Send

from app.core.config import Settings
from app.core.stand_lock import LOCKED_PATHS, StandLock
from app.main import create_app

KEY = "presenter-fixture-key"
ID = "00000000-0000-4000-8000-000000000000"

# Every mutating demo or global-admin route, core and gateway.
LOCKED = [
    ("POST", "/api/v1/demo/autopilot"),
    ("POST", f"/api/v1/demo/autopilot/{ID}/next"),
    ("POST", f"/api/v1/demo/autopilot/{ID}/reset"),
    ("POST", f"/jury/autopilot/{ID}/open/client"),
    ("POST", "/api/v1/call-check/demo/bank-call"),
    ("POST", "/mobile/v1/api/call-check/demo/bank-call"),
    ("POST", "/api/v1/trusted-contacts/simulator/update"),
    ("POST", f"/api/v1/soc/recipients/{ID}/flag"),
    ("POST", f"/api/v1/soc/approvals/{ID}/approve"),
    ("POST", f"/api/v1/soc/approvals/{ID}/reject"),
    ("POST", "/api/v1/soc/stoplist/propose"),
    ("POST", "/api/v1/soc/stoplist/registry"),
    ("POST", f"/api/v1/soc/stoplist/{ID}/renew"),
    ("POST", f"/api/v1/soc/stoplist/{ID}/remove"),
    ("PATCH", f"/mobile/v1/admin/staff/{ID}"),
]
OPEN = [
    ("POST", "/api/v1/transfers/evaluate"),
    ("POST", f"/api/v1/transfers/{ID}/cancel"),
    ("POST", "/mobile/v1/api/call-check"),
    ("POST", f"/api/v1/integrations/guardian/soc/cases/{ID}/actions"),
    ("GET", "/api/v1/soc/feed"),
    ("GET", f"/api/v1/soc/recipients/{ID}/flag"),
    ("GET", "/mobile/v1/admin/staff"),
]


async def reached(scope: Scope, receive: Receive, send: Send) -> None:
    await PlainTextResponse("reached")(scope, receive, send)


def client(key: str) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=StandLock(reached, key)), base_url="http://s")


@pytest.mark.parametrize(("method", "path"), LOCKED)
async def test_locked_without_the_key_and_open_with_it(method: str, path: str) -> None:
    async with client(KEY) as http:
        for headers in ({}, {"X-Presenter-Key": "wrong"}):
            assert (await http.request(method, path, headers=headers)).status_code == 423
        allowed = await http.request(method, path, headers={"X-Presenter-Key": KEY})
        assert allowed.status_code == 200
    async with client("") as http:
        assert (await http.request(method, path)).status_code == 423


@pytest.mark.parametrize(("method", "path"), OPEN)
async def test_ordinary_work_stays_open(method: str, path: str) -> None:
    async with client(KEY) as http:
        assert (await http.request(method, path)).status_code == 200


def test_the_real_core_has_no_unlisted_demo_route() -> None:
    app = create_app(Settings(stand_lock=True, presenter_key=SecretStr(KEY)))
    for path, operations in app.openapi()["paths"].items():
        concrete = re.sub(r"\{[^}]+\}", ID, path)
        mutating = set(operations) - {"get", "head", "options"}
        if mutating and re.search(r"demo|simulator|stoplist|approvals|/flag$", path):
            assert LOCKED_PATHS.search(concrete), path


async def test_the_core_locks_and_health_says_so() -> None:
    for locked in (True, False):
        app = create_app(Settings(stand_lock=locked, presenter_key=SecretStr(KEY)))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://s") as http:
            health = (await http.get("/health")).json()
            assert health.get("lock") == ("on" if locked else None)
            if locked:
                reply = await http.post("/api/v1/soc/stoplist/propose", json={})
                assert reply.status_code == 423
