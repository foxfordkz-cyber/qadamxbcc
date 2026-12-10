"""Four-eyes through the wallet gateway: two officer sessions, names set by the server."""

from collections.abc import AsyncIterator
from typing import Any

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.resources import Resources
from app.integrations.config import IntegrationSettings
from app.mobile_gateway.app import create_mobile_app
from app.mobile_gateway.config import MobileSettings
from app.mobile_gateway.passwords import encode
from tests.test_mobile_gateway import ADMIN_CODE, CLIENT_CODE, OTHER, PLATFORM_CODE, login
from tests.test_mobile_gateway import mobile_world as mobile_world

OFFICER2_CODE = "synthetic-second-officer-5647382910QWE"
API = "/mobile/v1/api"


@pytest.fixture
async def two_officers(
    session_factory: async_sessionmaker[AsyncSession],
    mobile_world: tuple[AsyncClient, Any],
) -> AsyncIterator[AsyncClient]:
    # mobile_world seeds the two synthetic accounts; this app adds the second officer.
    redis = fakeredis.FakeAsyncRedis()
    settings = Settings(database_url="sqlite+aiosqlite:///:memory:")
    res = Resources.build(settings, session_factory=session_factory, redis=redis)
    config = MobileSettings(
        enabled=True,
        client_code=SecretStr(CLIENT_CODE),
        admin_code=SecretStr(ADMIN_CODE),
        platform_code=SecretStr(PLATFORM_CODE),
        officer2_code=SecretStr(OFFICER2_CODE),
    )
    integrations = IntegrationSettings(enabled=True, signing_key=SecretStr("x" * 40))
    app = create_mobile_app(config, settings, res, integrations)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client
    await redis.aclose()


async def propose(http: AsyncClient, headers: dict[str, str]) -> dict[str, Any]:
    response = await http.post(
        f"{API}/soc/stoplist/propose",
        json={"recipient_id": str(OTHER), "note": "Транзит с 13 отправителей"},
        headers=headers,
    )
    assert response.status_code == 202, response.text
    return dict(response.json())


async def test_second_officer_activates_what_the_first_proposed(two_officers: AsyncClient) -> None:
    http = two_officers
    first = await login(http, ADMIN_CODE)
    second = await login(http, OFFICER2_CODE)
    proposal = await propose(http, first)
    assert proposal["proposed_by"] == "officer:admin_demo"

    pending = await http.get(f"{API}/soc/approvals", headers=second)
    assert [row["id"] for row in pending.json()] == [proposal["id"]]

    own = await http.post(f"{API}/soc/approvals/{proposal['id']}/approve", json={}, headers=first)
    assert own.status_code == 403
    assert own.json() == {"detail": "self_approval_refused"}

    approved = await http.post(
        f"{API}/soc/approvals/{proposal['id']}/approve", json={}, headers=second
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["state"] == "approved"
    assert approved.json()["decided_by"] == "officer:officer2_demo"

    again = await http.post(f"{API}/soc/approvals/{proposal['id']}/reject", json={}, headers=second)
    assert again.status_code == 409
    assert again.json() == {"detail": "approval_not_pending"}

    entries = (await http.get(f"{API}/soc/stoplist", headers=first)).json()
    assert [entry["recipient_id"] for entry in entries] == [str(OTHER)]
    chain = (await http.get(f"{API}/audit/verify", headers=first)).json()
    assert chain["ok"] is True


async def test_officer_name_comes_from_the_session_not_the_browser(
    two_officers: AsyncClient,
) -> None:
    http = two_officers
    first = await login(http, ADMIN_CODE)
    proposal = await propose(http, first)
    spoofed = await http.post(
        f"{API}/soc/approvals/{proposal['id']}/approve",
        json={},
        headers={**first, "X-SOC-Officer": "officer2_demo"},
    )
    assert spoofed.status_code == 403
    assert spoofed.json() == {"detail": "self_approval_refused"}


async def test_clients_cannot_reach_four_eyes(two_officers: AsyncClient) -> None:
    owner = await login(two_officers, CLIENT_CODE)
    for method, path in [
        ("GET", "soc/approvals"),
        ("GET", "audit/verify"),
        ("POST", "soc/stoplist/propose"),
    ]:
        response = await two_officers.request(method, f"{API}/{path}", json={}, headers=owner)
        assert response.status_code == 403


async def test_second_officer_code_is_refused_when_not_configured(
    mobile_world: tuple[AsyncClient, Any],
) -> None:
    http, _ = mobile_world
    response = await http.post("/mobile/v1/sessions", json={"code": OFFICER2_CODE})
    assert response.status_code == 401


@pytest.mark.parametrize(("password", "expected"), [("operator", 401), ("reviewer", 200)])
async def test_second_officer_needs_a_password_of_their_own(
    session_factory: async_sessionmaker[AsyncSession], password: str, expected: int
) -> None:
    cfg = Settings(database_url="sqlite+aiosqlite:///:memory:")
    redis = fakeredis.FakeAsyncRedis()
    res = Resources.build(cfg, session_factory=session_factory, redis=redis)
    mobile = MobileSettings(
        enabled=True,
        auth_mode="password",
        client_hash=SecretStr(encode("owner")),
        admin_hash=SecretStr(encode("operator")),
        officer2_hash=SecretStr(encode(password)),
    )
    app = create_mobile_app(mobile, cfg, res, IntegrationSettings())
    try:
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=ASGITransport(app), base_url="http://test") as http,
        ):
            response = await http.post(
                "/mobile/v1/auth/login", json={"login": "officer2_demo", "password": password}
            )
            assert response.status_code == expected
            if expected == 200:
                assert response.json()["role"] == "admin"
                assert response.json()["subject"] == str(mobile.officer2_id)
    finally:
        await redis.aclose()


async def test_session_and_staff_name_both_officers(two_officers: AsyncClient) -> None:
    http = two_officers
    second = await login(http, OFFICER2_CODE)
    me = (await http.get("/mobile/v1/session", headers=second)).json()
    assert me["role"] == "admin"
    assert me["officer"] == "officer2_demo"
    staff = await http.get("/mobile/v1/admin/staff", headers=await login(http, PLATFORM_CODE))
    assert [card["login"] for card in staff.json()["items"]] == ["admin_demo", "officer2_demo"]


async def test_suspending_the_second_officer_ends_only_their_session(
    two_officers: AsyncClient,
) -> None:
    http = two_officers
    first = await login(http, ADMIN_CODE)
    second = await login(http, OFFICER2_CODE)
    platform = await login(http, PLATFORM_CODE)
    staff = (await http.get("/mobile/v1/admin/staff", headers=platform)).json()["items"]
    target = staff[1]
    changed = await http.patch(
        f"/mobile/v1/admin/staff/{target['subject']}",
        json={"enabled": False, "expected_version": target["version"]},
        headers=platform,
    )
    assert changed.status_code == 200, changed.text
    assert (await http.get(f"{API}/soc/approvals", headers=second)).status_code == 401
    assert (await http.get(f"{API}/soc/approvals", headers=first)).status_code == 200
