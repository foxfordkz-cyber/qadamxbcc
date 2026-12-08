"""'Try the demo' on the team stand: one tap into the synthetic client, staff keep passwords."""

from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.kz import make_kz_iban
from app.core.resources import Resources
from app.integrations.config import IntegrationSettings
from app.mobile_gateway.app import create_mobile_app
from app.mobile_gateway.config import MobileSettings
from app.models import Account
from tests.test_mobile_gateway import ADMIN_CODE, CLIENT_CODE, OWNER, PLATFORM_CODE


async def world(
    session_factory: async_sessionmaker[AsyncSession], *, demo: bool
) -> AsyncIterator[AsyncClient]:
    async with session_factory() as session:
        session.add(
            Account(
                id=OWNER,
                iin="900101300001",
                iban=make_kz_iban("0000000000001"),
                phone="+77010000001",
                full_name="Synthetic User 1",
                device_id="mobile-1",
                avg_tx_amount=Decimal("40000"),
            )
        )
        await session.commit()
    redis = fakeredis.FakeAsyncRedis()
    settings = Settings(database_url="sqlite+aiosqlite:///:memory:")
    res = Resources.build(settings, session_factory=session_factory, redis=redis)
    config = MobileSettings(
        enabled=True,
        client_code=SecretStr(CLIENT_CODE),
        admin_code=SecretStr(ADMIN_CODE),
        platform_code=SecretStr(PLATFORM_CODE),
        demo_sessions=demo,
    )
    integrations = IntegrationSettings(enabled=True, signing_key=SecretStr("x" * 40))
    app = create_mobile_app(config, settings, res, integrations)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client,
    ):
        yield client
    await redis.aclose()


@pytest.fixture
async def demo_world(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[Any]:
    async for client in world(session_factory, demo=True):
        yield client


@pytest.fixture
async def closed_world(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[Any]:
    async for client in world(session_factory, demo=False):
        yield client


async def test_demo_session_opens_the_synthetic_client_without_typing(demo_world: Any) -> None:
    http: AsyncClient = demo_world
    response = await http.post("/api/v1/demo/sessions", json={"role": "client", "lang": "ru"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["role"] == "client"
    assert body["subject"] == str(OWNER)
    assert body["demo"] is True
    assert body["lang"] == "ru"
    assert response.headers["cache-control"] == "no-store"
    headers = {"Authorization": f"Bearer {body['token']}"}
    account = await http.get("/mobile/v1/account", headers=headers)
    assert account.status_code == 200, account.text


async def test_demo_session_never_opens_staff_roles(demo_world: Any) -> None:
    http: AsyncClient = demo_world
    for role in ("officer", "platform"):
        response = await http.post("/api/v1/demo/sessions", json={"role": role})
        assert response.status_code == 403
    assert (await http.post("/api/v1/demo/sessions", json={"role": "admin"})).status_code == 422


async def test_web_demo_session_uses_the_http_only_cookie(demo_world: Any) -> None:
    http: AsyncClient = demo_world
    response = await http.post(
        "/api/v1/demo/sessions",
        json={"role": "client", "lang": "kk"},
        headers={"X-Qadam-Web": "1", "Origin": "https://test", "Sec-Fetch-Site": "same-origin"},
    )
    assert response.status_code == 200, response.text
    assert "token" not in response.json()
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie


async def test_demo_session_is_rate_limited(demo_world: Any) -> None:
    http: AsyncClient = demo_world
    codes = [
        (await http.post("/api/v1/demo/sessions", json={"role": "client"})).status_code
        for _ in range(11)
    ]
    assert codes[:10] == [200] * 10
    assert codes[10] == 429


async def test_demo_session_is_off_unless_configured(closed_world: Any) -> None:
    http: AsyncClient = closed_world
    response = await http.post("/api/v1/demo/sessions", json={"role": "client"})
    assert response.status_code in (404, 405)
