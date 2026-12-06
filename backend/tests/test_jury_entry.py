import re
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from redis.asyncio import Redis

from app.mobile_gateway import jury_entry
from app.mobile_gateway.config import MobileSettings
from app.mobile_gateway.jury_entry import LINK_SECONDS, DemoLinks, RateGate
from app.mobile_gateway.jury_rooms import ROOM_COOKIE, create_jury_app
from app.mobile_gateway.passwords import encode
from scripts.jury_wallet import JuryStorage

ORIGIN = "https://jury.test"
NAVIGATE = {"sec-fetch-dest": "document", "sec-fetch-mode": "navigate"}
WEB = "__Host-qadam-session"


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


def test_links_are_single_use_and_expire_after_ten_minutes() -> None:
    clock = Clock()
    links = DemoLinks(clock=clock)
    token = links.mint("officer", "ru")

    assert links.valid(token)
    assert links.consume(token) == ("officer", "ru")
    assert links.consume(token) is None
    late = links.mint("client", "kk")
    clock.now += LINK_SECONDS + 1
    assert links.consume(late) is None


def test_links_reject_forged_and_foreign_tokens() -> None:
    links = DemoLinks()
    body, signature = links.mint("client", "kk").split(".")
    forged = jury_entry._b64(b'{"r":"platform","l":"kk","n":"x","e":9999999999}')

    assert links.consume(forged + "." + signature) is None
    assert links.consume(body + "." + signature[:-2] + "AA") is None
    assert DemoLinks().consume(body + "." + signature) is None
    assert links.consume("not-a-token") is None


def test_rate_gate_limits_each_peer_and_the_whole_stand() -> None:
    clock = Clock()
    gate = RateGate(per_peer=2, total=3, clock=clock)

    assert [gate.admit("a") for _ in range(3)] == [True, True, False]
    assert gate.admit("b") is True
    assert gate.admit("c") is False
    clock.now += 60
    assert gate.admit("a") is True


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> JuryStorage:
    from app.mobile_gateway import app as gateway

    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "index.html").write_text("<html data-web-wallet data-install><body></body></html>")
    monkeypatch.setattr(gateway, "WEB_ASSETS", assets)
    monkeypatch.setenv("BCC_JURY_PUBLIC_ORIGIN", ORIGIN)
    directory = tmp_path / "rooms"
    directory.mkdir()
    server = fakeredis.FakeServer()

    def connect(slot: int) -> Redis:
        return fakeredis.FakeAsyncRedis(server=server, db=slot)

    mobile = MobileSettings(
        enabled=True,
        auth_mode="password",
        ephemeral_store=True,
        client_hash=SecretStr(encode("customer fixture")),
        admin_hash=SecretStr(encode("officer fixture")),
        platform_hash=SecretStr(encode("platform fixture")),
    )
    return JuryStorage(directory, connect, mobile)


@pytest.fixture
async def stand(storage: JuryStorage) -> AsyncIterator[Callable[[], AsyncClient]]:
    app = create_jury_app(storage.room, history_factory=storage.history_room)
    clients: list[AsyncClient] = []

    def browser() -> AsyncClient:
        client = AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN)
        clients.append(client)
        return client

    async with app.router.lifespan_context(app):
        yield browser
        for client in clients:
            await client.aclose()


async def mint(http: AsyncClient, role: str, lang: str = "kk") -> str:
    reply = await http.post("/api/v1/demo/sessions", json={"role": role, "lang": lang})
    assert reply.status_code == 200
    body = reply.json()
    assert body["expires_in"] == LINK_SECONDS
    assert body["url"].startswith(ORIGIN + "/jury/enter/")
    return str(body["url"]).removeprefix(ORIGIN)


async def session_role(http: AsyncClient, location: str) -> str:
    match = re.fullmatch(r"/wallet/#saq-enter=([0-9a-f-]{36})(?:&lang=(kk|ru))?", location)
    assert match, location
    reply = await http.get(
        "/mobile/v1/session", headers={"x-qadam-web": "1", "x-qadam-subject": match[1]}
    )
    assert reply.status_code == 200
    return str(reply.json()["role"])


async def test_one_tap_link_signs_in_each_role_without_a_password(
    stand: Callable[[], AsyncClient],
) -> None:
    roles = {"client": "client", "officer": "admin", "platform": "platform_admin"}
    for role, expected in roles.items():
        http = stand()
        path = await mint(http, role, "ru")
        reply = await http.get(path, headers=NAVIGATE)

        assert reply.status_code == 303
        assert reply.headers["location"].endswith("&lang=ru")
        assert http.cookies.get(ROOM_COOKIE)
        assert http.cookies.get(WEB)
        assert await session_role(http, reply.headers["location"]) == expected


async def test_a_link_works_once_and_previews_do_not_spend_it(
    stand: Callable[[], AsyncClient],
) -> None:
    http = stand()
    path = await mint(http, "client")

    preview = await http.get(path)
    assert preview.status_code == 200
    assert f'action="{path}"' in preview.text
    first = await http.get(path, headers=NAVIGATE)
    again = await stand().get(path, headers=NAVIGATE)

    assert first.status_code == 303
    assert again.status_code == 410


async def test_confirmation_post_requires_the_same_origin(
    stand: Callable[[], AsyncClient],
) -> None:
    http = stand()
    path = await mint(http, "client")

    hostile = await http.post(path, headers={"origin": "https://evil.example"})
    confirmed = await http.post(path, headers={"origin": ORIGIN})

    assert hostile.status_code == 403
    assert confirmed.status_code == 303


async def test_second_role_reuses_the_browser_room_and_rooms_stay_isolated(
    stand: Callable[[], AsyncClient],
) -> None:
    jury = stand()
    client_entry = await jury.get(await mint(jury, "client"), headers=NAVIGATE)
    room = jury.cookies.get(ROOM_COOKIE)
    officer_entry = await jury.get(await mint(jury, "officer"), headers=NAVIGATE)

    assert jury.cookies.get(ROOM_COOKIE) == room
    assert await session_role(jury, officer_entry.headers["location"]) == "admin"

    other = stand()
    await other.get(await mint(other, "client"), headers=NAVIGATE)
    assert other.cookies.get(ROOM_COOKIE) != room
    # A session from one room is unknown inside another room.
    other.cookies.set(WEB, str(jury.cookies.get(WEB)), domain="jury.test")
    subject = client_entry.headers["location"].split("=")[1].split("&")[0]
    stolen = await other.get(
        "/mobile/v1/session", headers={"x-qadam-web": "1", "x-qadam-subject": subject}
    )
    assert stolen.status_code == 401


async def test_direct_role_link_and_rate_limit(
    stand: Callable[[], AsyncClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    http = stand()
    entry = await http.get("/jury/demo/officer?lang=kk", headers=NAVIGATE)
    assert entry.status_code == 303
    assert await session_role(http, entry.headers["location"]) == "admin"
    assert (await http.get("/jury/demo/root")).status_code == 404
    assert (await http.get("/jury/demo/client")).status_code == 200
    assert (await http.get("/jury/demo/client?lang=en")).status_code == 404
    landing = await stand().get("/jury")
    assert 'action="/jury/demo/officer"' in landing.text
    plain = await stand().post("/jury/demo/client", headers={"origin": ORIGIN})
    assert plain.status_code == 303
    assert "&lang=" not in plain.headers["location"]


async def test_minting_is_rate_limited_per_address(
    storage: JuryStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(jury_entry, "PER_PEER_PER_MINUTE", 2)
    app = create_jury_app(storage.room)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as http,
    ):
        codes = [
            (await http.post("/api/v1/demo/sessions", json={"role": "client"})).status_code
            for _ in range(3)
        ]
        bad = await http.post("/api/v1/demo/sessions", json={"role": "root"})

    assert codes == [200, 200, 429]
    assert bad.status_code == 422


async def test_the_site_may_request_links_across_origins(storage: JuryStorage) -> None:
    app = create_jury_app(storage.room)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as http,
    ):
        allowed = await http.options(
            "/api/v1/demo/sessions",
            headers={
                "origin": jury_entry.DEFAULT_SITE,
                "access-control-request-method": "POST",
                "access-control-request-headers": "content-type",
            },
        )
        foreign = await http.options(
            "/api/v1/demo/sessions",
            headers={"origin": "https://evil.example", "access-control-request-method": "POST"},
        )

    assert allowed.headers["access-control-allow-origin"] == jury_entry.DEFAULT_SITE
    assert "access-control-allow-origin" not in foreign.headers
