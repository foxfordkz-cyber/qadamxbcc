import gc
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import fakeredis
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from redis.asyncio import Redis

from app.mobile_gateway import jury_entry
from app.mobile_gateway.config import MobileSettings
from app.mobile_gateway.jury_autopilot import STEPS
from app.mobile_gateway.jury_rooms import ROOM_COOKIE, create_jury_app
from app.mobile_gateway.passwords import encode
from scripts.jury_wallet import JuryStorage

ORIGIN = "https://jury.test"
NAVIGATE = {"sec-fetch-dest": "document", "sec-fetch-mode": "navigate"}
API = "/api/v1/demo/autopilot"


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
async def stand(storage: JuryStorage) -> AsyncIterator[tuple[FastAPI, AsyncClient]]:
    app = create_jury_app(storage.room, history_factory=storage.history_room)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as http,
    ):
        yield app, http


def outcome(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Everything a presenter shows, minus ids, clocks and timings."""
    volatile = {
        "transaction_id",
        "check_id",
        "notice_id",
        "case_id",
        "expires_at",
        "cooling_off_until",
    }
    return [
        {
            "key": step["key"],
            "status": step["status"],
            **{k: v for k, v in step["result"].items() if k not in volatile},
        }
        for step in state["steps"]
    ]


async def run_all(http: AsyncClient, room: str) -> dict[str, Any]:
    state: dict[str, Any] = {}
    full: list[str] = []

    def watch(phase: str, info: dict[str, int]) -> None:
        if phase == "stop" and info["generation"] == 2:
            full.append(state["next"]["key"] if state else STEPS[0].key)

    gc.callbacks.append(watch)
    try:
        for number in range(1, len(STEPS) + 1):
            reply = await http.post(f"{API}/{room}/next", params={"step": number})
            assert reply.status_code == 200, reply.text
            state = reply.json()
            assert state["step"] == number
            done = state["steps"][number - 1]
            assert done["status"] == "done"
            assert done["latency_ms"] < 300, (done["key"], done["latency_ms"])
    finally:
        gc.callbacks.remove(watch)
    # A full collection stops the whole process, every room included, for 0.3-2 s. The
    # lease collects its setup garbage before the first step, so none is left for these.
    assert not full, full
    return state


async def test_autopilot_runs_the_full_chain_twice_with_identical_results(
    stand: tuple[FastAPI, AsyncClient],
) -> None:
    _, http = stand
    created = await http.post(API)
    assert created.status_code == 201, created.text
    opening = created.json()
    room = opening["room"]
    assert opening["step"] == 0
    assert opening["next"]["key"] == "transfer"
    assert [s["key"] for s in opening["steps"]] == [s.key for s in STEPS]
    assert all(s["caption_kk"] and s["caption_ru"] for s in opening["steps"])
    assert opening["links"]["client"] == f"{ORIGIN}/jury/autopilot/{room}/open/client"
    assert opening["links"]["guardian"].startswith(ORIGIN + "/jury/invite-contact/")

    first = await run_all(http, room)
    steps = {step["key"]: step["result"] for step in first["steps"]}
    assert first["done"] is True
    assert first["next"] is None
    assert steps["transfer"]["amount_kzt"] == 450_000
    assert steps["transfer"]["is_new_recipient"] is True
    assert steps["transfer"]["status"] == "cooling_off"
    assert steps["hold"]["status"] == "cooling_off"
    assert "FAMILY_APPROVAL_REQUIRED" in steps["hold"]["codes"]
    assert steps["hold"]["reasons_kk"]
    assert steps["hold"]["reasons_ru"]
    assert steps["call_check"]["verified"] is False
    assert steps["guardian_notice"]["channel"] == "simulated_guardian"
    assert steps["guardian_notice"]["state"] == "NOTIFICATION_SENT"
    assert steps["guardian_scam"]["state"] == "SUSPICION_REPORTED"
    assert steps["guardian_scam"]["transfer"] == "cooling_off"
    assert steps["soc_case"]["source"] == "guardian_signal"
    assert steps["soc_case"]["open_cases"] == 1
    assert steps["officer_decision"]["state"] == "CLOSED"
    assert steps["client_cancel"]["status"] == "cancelled"
    assert steps["client_cancel"]["balance_unchanged"] is True
    assert steps["client_cancel"]["active_pause"] is None

    reset = await http.post(f"{API}/{room}/reset")
    assert reset.status_code == 200, reset.text
    assert reset.json()["step"] == 0
    assert reset.json()["run"] == 2
    assert reset.json()["links"] == opening["links"]
    second = await run_all(http, room)

    assert outcome(second) == outcome(first)
    assert second["steps"][0]["result"]["transaction_id"] != steps["transfer"]["transaction_id"]


async def test_steps_are_idempotent_and_ordered(stand: tuple[FastAPI, AsyncClient]) -> None:
    _, http = stand
    room = (await http.post(API)).json()["room"]
    once = (await http.post(f"{API}/{room}/next", params={"step": 1})).json()
    again = await http.post(f"{API}/{room}/next", params={"step": 1})
    assert again.status_code == 200
    assert again.json() == once
    skipped = await http.post(f"{API}/{room}/next", params={"step": 3})
    assert skipped.status_code == 409
    assert skipped.json() == {"detail": "step_out_of_order", "expected": 2}
    assert (await http.get(f"{API}/{room}/state")).json() == once
    plain = (await http.post(f"{API}/{room}/next")).json()
    assert plain["step"] == 2


async def test_links_open_the_autopilot_room_as_each_role(
    stand: tuple[FastAPI, AsyncClient], storage: JuryStorage
) -> None:
    app, http = stand
    room = (await http.post(API)).json()["room"]
    preview = await http.get(f"/jury/autopilot/{room}/open/client?lang=ru")
    assert preview.status_code == 200
    assert 'action="/jury/autopilot/' in preview.text
    assert ROOM_COOKIE not in preview.cookies
    async with AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as browser:
        opened = await browser.get(f"/jury/autopilot/{room}/open/officer?lang=kk", headers=NAVIGATE)
        assert opened.status_code == 303
        assert opened.headers["location"].endswith("&lang=kk")
        assert browser.cookies[ROOM_COOKIE] == room
        foreign = await browser.post(f"/jury/autopilot/{room}/open/client")
        assert foreign.status_code == 403
    unknown = await http.get("/jury/autopilot/not-a-room/open/client", headers=NAVIGATE)
    assert unknown.status_code == 404
    assert (
        await http.get(f"/jury/autopilot/{room}/open/platform", headers=NAVIGATE)
    ).status_code == 404
    assert (await http.get(f"{API}/not-a-room/state")).status_code == 404
    assert (await http.post(f"{API}/not-a-room/next")).status_code == 404


async def test_a_plain_jury_room_cannot_be_driven(stand: tuple[FastAPI, AsyncClient]) -> None:
    _, http = stand
    assert (await http.post("/jury/start", headers={"Origin": ORIGIN})).status_code == 303
    key = http.cookies[ROOM_COOKIE]
    assert (await http.post(f"{API}/{key}/next")).status_code == 404
    assert (await http.post(f"{API}/{key}/reset")).status_code == 404


async def test_the_presenter_page_may_call_across_origins(
    stand: tuple[FastAPI, AsyncClient],
) -> None:
    _, http = stand
    site = {"origin": jury_entry.DEFAULT_SITE}
    created = await http.post(API, headers=site)
    assert created.headers["access-control-allow-origin"] == jury_entry.DEFAULT_SITE
    room = created.json()["room"]
    state = await http.get(f"{API}/{room}/state", headers=site)
    assert state.headers["access-control-allow-origin"] == jury_entry.DEFAULT_SITE
    assert "access-control-allow-credentials" not in state.headers
    assert created.headers["cache-control"] == "no-store"


async def test_room_creation_is_rate_limited(stand: tuple[FastAPI, AsyncClient]) -> None:
    _, http = stand
    replies = [(await http.post(API)).status_code for _ in range(4)]
    assert replies == [201, 201, 201, 429]
