"""Undeliverable second confirmation: no doomed notification, one SOC case, hold kept."""

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from decimal import Decimal
from typing import Any

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.kz import make_kz_iban
from app.core.resources import Resources
from app.db.base import utcnow
from app.integrations.cases.models import FraudCase
from app.integrations.config import IntegrationSettings
from app.integrations.models import ContactNotification, GuardianReport
from app.integrations.telegram.fake_adapter import FakeTelegramAdapter
from app.integrations.telegram.service import TrustedContactService
from app.integrations.telegram.worker import deliver_one
from app.mobile_gateway.app import create_mobile_app
from app.mobile_gateway.config import MobileSettings
from app.mobile_gateway.hold_review import escalate_unavailable
from app.models import Account, Transaction, TransactionStatus
from app.models.family_approval import FamilyApproval
from app.services.transfers import TransferService
from tests.test_mobile_gateway import CLIENT_CODE, OTHER, OWNER, login
from tests.test_second_confirmation import ANSWERS, API, CHECK, SETTINGS, contact, evaluate

CONTACT_CHAT = "510001"
REVIEW = "/mobile/v1/protection/{}/review"


@pytest.fixture
async def world(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[tuple[AsyncClient, IntegrationSettings]]:
    async with session_factory() as session:
        for index, account_id in enumerate([OWNER, OTHER], 1):
            session.add(
                Account(
                    id=account_id,
                    iin=f"90010130000{index}",
                    iban=make_kz_iban(f"{index:013d}"),
                    phone=f"+7701000000{index}",
                    full_name=f"Synthetic User {index}",
                    device_id=f"mobile-{index}",
                    avg_tx_amount=Decimal("250000") if account_id == OWNER else Decimal("40000"),
                )
            )
        await session.commit()
    redis = fakeredis.FakeAsyncRedis()
    settings = Settings(database_url="sqlite+aiosqlite:///:memory:")
    res = Resources.build(settings, session_factory=session_factory, redis=redis)
    config = MobileSettings(
        enabled=True,
        client_code=SecretStr(CLIENT_CODE),
        admin_code=SecretStr("synthetic-admin-code-0987654321XYZ"),
        platform_code=SecretStr("synthetic-platform-code-1092837465ABC"),
    )
    integrations = IntegrationSettings(enabled=True, signing_key=SecretStr("x" * 40))
    app = create_mobile_app(config, settings, res, integrations)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client, integrations
    await redis.aclose()


def live_without_owner_chat(cfg: IntegrationSettings) -> None:
    """The staging shape: real Telegram test mode, allowlisted contact, no owner chat."""
    cfg.telegram_mode = "test"
    cfg.telegram_allowed_chat_ids = [int(CONTACT_CHAT)]
    cfg.family_owner_chats = {}


async def enable_policy(client: AsyncClient, auth: dict[str, str], db: AsyncSession) -> uuid.UUID:
    member = contact(OWNER, CONTACT_CHAT)
    db.add(member)
    await db.commit()
    result = await client.post(
        SETTINGS, headers=auth, json={"action": "enable", "contact_id": str(member.id)}
    )
    assert result.status_code == 200, result.text
    return member.id


async def counts(factory: async_sessionmaker[AsyncSession], tid: uuid.UUID) -> dict[str, int]:
    async with factory() as db:
        cases = await db.scalar(
            select(func.count())
            .select_from(FraudCase)
            .join(GuardianReport, GuardianReport.id == FraudCase.report_id)
            .where(GuardianReport.transaction_id == tid)
        )
        notices = await db.scalar(
            select(func.count())
            .select_from(ContactNotification)
            .where(ContactNotification.transaction_id == tid)
        )
        approvals = await db.scalar(
            select(func.count())
            .select_from(FamilyApproval)
            .where(FamilyApproval.transaction_id == tid)
        )
        return {"cases": cases or 0, "notices": notices or 0, "approvals": approvals or 0}


async def assert_handed_off(
    client: AsyncClient,
    auth: dict[str, str],
    factory: async_sessionmaker[AsyncSession],
    cfg: IntegrationSettings,
    tx: dict[str, Any],
) -> None:
    tid = uuid.UUID(tx["transaction_id"])
    assert tx["status"] == "cooling_off"
    assert any(r["code"] == "FAMILY_APPROVAL_REQUIRED" for r in tx["reasons"])
    # Hold kept, approval requirement recorded, nothing queued for Telegram, one SOC case.
    assert await counts(factory, tid) == {"cases": 1, "notices": 0, "approvals": 1}
    state = (await client.get(CHECK.format(tid), headers=auth)).json()
    second = state["second_confirmation"]
    assert second["state"] == "unavailable"
    assert second["handed_to_officer"] is True
    assert state["review_report_id"] is not None
    # The delivery worker has nothing to attempt, so no Telegram call can be made.
    adapter = FakeTelegramAdapter()
    assert not await deliver_one(factory, adapter, cfg)
    assert adapter.messages == {}
    # Money is never released automatically, even after the pause has elapsed.
    resolve = f"{API}/{tid}/resolve-cooling"
    early = await client.post(resolve, headers=auth, json={"answers": ANSWERS})
    assert early.status_code == 200
    assert early.json()["status"] == "cooling_off"
    async with factory() as db:
        row = await db.get(Transaction, tid)
        assert row is not None
        row.cooling_until = utcnow() - timedelta(seconds=1)
        await db.commit()
    late = await client.post(resolve, headers=auth, json={"answers": ANSWERS})
    assert late.status_code == 409
    assert (await client.get(f"{API}/{tid}", headers=auth)).json()["status"] == "cooling_off"


async def test_unconfigured_owner_chat_hands_off_without_a_notification(
    world: tuple[AsyncClient, IntegrationSettings],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, cfg = world
    auth = await login(client)
    async with session_factory() as db:
        await enable_policy(client, auth, db)
    live_without_owner_chat(cfg)
    key = uuid.uuid4()
    tx = await evaluate(client, auth, "250000", key)
    await assert_handed_off(client, auth, session_factory, cfg, tx)
    tid = uuid.UUID(tx["transaction_id"])
    # A repeated request and every later trigger resolve to the same single case.
    again = await evaluate(client, auth, "250000", key)
    assert again["transaction_id"] == tx["transaction_id"]
    first = await client.post(REVIEW.format(tid), headers=auth, json={})
    second = await client.post(REVIEW.format(tid), headers=auth, json={})
    assert first.status_code == second.status_code == 200
    assert first.json()["report_id"] == second.json()["report_id"]
    await escalate_unavailable(session_factory)
    await escalate_unavailable(session_factory)
    assert await counts(session_factory, tid) == {"cases": 1, "notices": 0, "approvals": 1}
    async with session_factory() as db:
        case = await db.get(FraudCase, uuid.UUID(first.json()["report_id"]))
        assert case is not None
        assert case.source == "guardian_timeout"
        assert case.state == "NEW"


async def test_revoked_or_missing_contact_hands_off_in_every_mode(
    world: tuple[AsyncClient, IntegrationSettings],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, cfg = world
    auth = await login(client)
    async with session_factory() as db:
        member = await enable_policy(client, auth, db)
        await TrustedContactService(db, cfg).revoke(member, chat_id=int(CONTACT_CHAT))
    assert cfg.telegram_mode == "fake"
    tx = await evaluate(client, auth, "250000", uuid.uuid4())
    await assert_handed_off(client, auth, session_factory, cfg, tx)
    # The next identical-terms request is a new transfer and gets its own, single case.
    other = await evaluate(client, auth, "250000", uuid.uuid4())
    assert other["transaction_id"] != tx["transaction_id"]
    assert await counts(session_factory, uuid.UUID(other["transaction_id"])) == {
        "cases": 1,
        "notices": 0,
        "approvals": 1,
    }


async def test_ready_channel_still_queues_exactly_one_notification(
    world: tuple[AsyncClient, IntegrationSettings],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, cfg = world
    auth = await login(client)
    async with session_factory() as db:
        await enable_policy(client, auth, db)
    live_without_owner_chat(cfg)
    cfg.telegram_allowed_chat_ids = [int(CONTACT_CHAT), 510099]
    cfg.family_owner_chats = {OWNER: 510099}
    tx = await evaluate(client, auth, "250000", uuid.uuid4())
    tid = uuid.UUID(tx["transaction_id"])
    assert tx["status"] == "cooling_off"
    assert await counts(session_factory, tid) == {"cases": 0, "notices": 1, "approvals": 1}
    second = (await client.get(CHECK.format(tid), headers=await login(client))).json()
    assert second["second_confirmation"]["state"] == "pending"
    assert second["review_report_id"] is None


async def test_monitor_creates_the_single_case_if_the_inline_hand_off_failed(
    world: tuple[AsyncClient, IntegrationSettings],
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, cfg = world
    auth = await login(client)
    async with session_factory() as db:
        await enable_policy(client, auth, db)
    live_without_owner_chat(cfg)

    async def skipped(self: TransferService, tx_id: uuid.UUID) -> None:
        return None

    monkeypatch.setattr(TransferService, "_hand_off_unavailable_approval", skipped)
    tx = await evaluate(client, auth, "250000", uuid.uuid4())
    tid = uuid.UUID(tx["transaction_id"])
    assert await counts(session_factory, tid) == {"cases": 0, "notices": 0, "approvals": 1}
    state = (await client.get(CHECK.format(tid), headers=auth)).json()
    assert state["second_confirmation"] == {
        "state": "unavailable",
        "expires_at": state["second_confirmation"]["expires_at"],
        "handed_to_officer": False,
        "contact_alias": "Близкий",
        "approved": False,
    }
    for _ in range(3):
        await escalate_unavailable(session_factory)
    assert await counts(session_factory, tid) == {"cases": 1, "notices": 0, "approvals": 1}
    async with session_factory() as db:
        held = await db.get(Transaction, tid)
        assert held is not None
        assert held.status == TransactionStatus.COOLING_OFF
