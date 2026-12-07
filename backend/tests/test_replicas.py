"""Two API replicas over one database and one Redis decide exactly like a single replica.

Velocity lives in Redis, graph edges and settlements in the database. With
``BCC_SHARED_GRAPH_READS=true`` every evaluation re-reads the recipient's neighbourhood
from the shared ``graph_edges`` rows, so a transfer scored on replica B sees what replica A
committed a moment earlier. Without it each replica scores from its own resident graph and
the second replica misses part of a drop hub's fan-in; that mode is for one worker only.
"""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from decimal import Decimal
from typing import Any

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.kz import make_kz_iban
from app.core.resources import Resources
from app.db.base import Base
from app.db.session import build_engine, build_session_factory
from app.main import create_app
from app.models import Account
from tests.clock import pin_server_clock
from tests.test_api import API, DAY

NAMES = ["alice", "bob", "victim", "scammer", "dana", "hub", "cashout"] + [
    f"feeder{i}" for i in range(10)
]
CALL = {"active_call": True}
# Ordinary payments, a drop hub collecting from ten feeders and cashing out, a scam during
# a call to the hub, repeated payments to new payees and a test transfer before a large one.
SCRIPT: list[tuple[str, str, int, dict[str, Any]]] = [
    ("alice", "bob", 25_000, {}),
    *[(f"feeder{i}", "hub", 60_000 + 5_000 * i, {}) for i in range(10)],
    ("hub", "cashout", 600_000, {"from_deposit": True}),
    ("alice", "hub", 300_000, CALL),
    ("victim", "scammer", 120_000, {}),
    ("victim", "dana", 110_000, {}),
    ("victim", "scammer", 130_000, CALL),
    ("bob", "dana", 500, {}),
    ("bob", "dana", 250_000, CALL),
    ("alice", "bob", 30_000, {}),
    ("dana", "victim", 20_000, {}),
    ("alice", "dana", 900_000, {"active_call": True, "from_deposit": True}),
]


@asynccontextmanager
async def bank(replicas: int) -> AsyncIterator[tuple[dict[str, str], list[AsyncClient]]]:
    """One fresh database and Redis shared by ``replicas`` independent API processes."""
    async with AsyncExitStack() as stack:
        engine = build_engine("sqlite+aiosqlite:///:memory:")
        stack.push_async_callback(engine.dispose)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        sessions = build_session_factory(engine)
        ids: dict[str, str] = {}
        async with sessions() as session:
            accounts = {
                name: Account(
                    iin=f"9001013{n:05d}",
                    iban=make_kz_iban(f"{n:013d}"),
                    phone=f"+7701{n:07d}",
                    full_name=f"{name.capitalize()} Testov",
                    device_id=f"dev-{name}",
                    avg_tx_amount=Decimal("40000"),
                )
                for n, name in enumerate(NAMES, start=1)
            }
            session.add_all(accounts.values())
            await session.commit()
            ids = {name: str(account.id) for name, account in accounts.items()}
        server = fakeredis.FakeServer()
        clients = []
        for _ in range(replicas):
            redis = fakeredis.FakeAsyncRedis(server=server)
            stack.push_async_callback(redis.aclose)
            settings = Settings(
                database_url="sqlite+aiosqlite:///:memory:", shared_graph_reads=True
            )
            app = create_app(
                settings, Resources.build(settings, session_factory=sessions, redis=redis)
            )
            await stack.enter_async_context(app.router.lifespan_context(app))
            clients.append(
                await stack.enter_async_context(
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
                )
            )
        yield ids, clients


async def replay(replicas: int) -> list[tuple[str, int, list[str], bool]]:
    decisions = []
    async with bank(replicas) as (ids, clients):
        for n, (sender, recipient, amount, context) in enumerate(SCRIPT):
            reply = await clients[n % replicas].post(
                f"{API}/transfers/evaluate",
                json={
                    "sender_id": ids[sender],
                    "recipient_id": ids[recipient],
                    "amount": str(amount),
                    "context": context,
                },
            )
            assert reply.status_code == 200, reply.text
            body = reply.json()
            decisions.append(
                (
                    body["status"],
                    body["risk_score"],
                    sorted(reason["code"] for reason in body["reasons"]),
                    body["is_new_recipient"],
                )
            )
    return decisions


async def test_two_replicas_decide_exactly_like_one(monkeypatch: pytest.MonkeyPatch) -> None:
    pin_server_clock(monkeypatch, DAY)
    single = await replay(1)
    alternating = await replay(2)

    assert alternating == single
    statuses = {decision[0] for decision in single}
    assert {"approved", "cooling_off"} <= statuses, single
