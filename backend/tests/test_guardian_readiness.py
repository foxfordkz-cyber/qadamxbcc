"""Why a trusted-person approval is (un)available: statuses, /ready, delivery and audit."""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.kz import make_kz_iban
from app.integrations.config import IntegrationSettings
from app.integrations.models import ContactNotification, IntegrationAudit
from app.integrations.telegram.fake_adapter import FakeTelegramAdapter
from app.integrations.telegram.schemas import NotificationState
from app.integrations.telegram.service import TrustedContactService
from app.integrations.telegram.worker import deliver_one
from app.mobile_gateway.hold_review import escalate_due
from app.mobile_gateway.jury_contact import install_jury_contact
from app.models import Account
from tests.test_approval_unavailable import (
    CONTACT_CHAT,
    counts,
    enable_policy,
    live_without_owner_chat,
)
from tests.test_approval_unavailable import world as world
from tests.test_mobile_gateway import OWNER, login
from tests.test_second_confirmation import CHECK, evaluate

OWNER_CHAT = 510099


def test_status_matrix_names_the_missing_piece() -> None:
    owner, key = uuid.uuid4(), "x" * 40
    off = IntegrationSettings(enabled=False)
    assert off.guardian_status() == "integrations_disabled"
    assert off.approval_channel_status(owner, 1) == "integrations_disabled"
    fake = IntegrationSettings(enabled=True, signing_key=SecretStr(key), telegram_mode="fake")
    assert fake.guardian_status() == fake.approval_channel_status(owner, 7) == "ready"
    live = IntegrationSettings.model_construct(
        enabled=True,
        telegram_mode="test",
        telegram_allowed_chat_ids=[11, 22],
        family_owner_chats={},
        circle_web_owners={},
    )
    assert live.guardian_status() == "owner_channel_missing"
    assert live.approval_channel_status(owner, 11) == "owner_channel_missing"
    live.family_owner_chats = {owner: 22}
    assert live.guardian_status() == "ready"
    assert live.approval_channel_status(owner, 11) == "ready"
    assert live.approval_channel_status(owner, 22) == "contact_chat_is_owner_chat"
    assert live.approval_channel_status(owner, 99) == "contact_chat_not_allowlisted"
    live.telegram_allowed_chat_ids = [22]
    assert live.guardian_status() == "contact_chat_not_allowlisted"
    live.telegram_mode = "disabled"
    assert live.guardian_status() == "telegram_disabled"


async def test_staging_shape_is_reported_and_ready_when_configured(
    world: tuple[AsyncClient, IntegrationSettings],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, cfg = world
    auth = await login(client)
    live_without_owner_chat(cfg)
    snapshot = (await client.get("/mobile/v1/protection/second-confirmation", headers=auth)).json()
    assert snapshot["owner_channel_ready"] is False
    assert snapshot["channel_status"] == "owner_channel_missing"
    assert snapshot["contacts"] == []
    public = await client.get("/ready")
    assert public.json()["guardian"] == "degraded"
    assert "owner_channel_missing" not in public.text, "no configuration detail on the public page"
    cfg.telegram_allowed_chat_ids = [int(CONTACT_CHAT), OWNER_CHAT]
    cfg.family_owner_chats = {OWNER: OWNER_CHAT}
    fixed = (await client.get("/mobile/v1/protection/second-confirmation", headers=auth)).json()
    assert fixed["owner_channel_ready"] is True
    assert fixed["channel_status"] == "ready"
    assert (await client.get("/ready")).json()["guardian"] == "ready"


async def test_late_configuration_loss_is_recorded_with_its_real_reason(
    world: tuple[AsyncClient, IntegrationSettings],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, cfg = world
    auth = await login(client)
    async with session_factory() as db:
        await enable_policy(client, auth, db)
    live_without_owner_chat(cfg)
    cfg.telegram_allowed_chat_ids = [int(CONTACT_CHAT), OWNER_CHAT]
    cfg.family_owner_chats = {OWNER: OWNER_CHAT}
    tx = await evaluate(client, auth, "250000", uuid.uuid4())
    assert (await counts(session_factory, uuid.UUID(tx["transaction_id"])))["notices"] == 1
    cfg.family_owner_chats = {}
    adapter = FakeTelegramAdapter()
    assert await deliver_one(session_factory, adapter, cfg)
    assert adapter.messages == {}, "nothing reached Telegram"
    async with session_factory() as db:
        notice = await db.scalar(select(ContactNotification))
        assert notice is not None
        assert notice.state == NotificationState.FAILED
        assert notice.error_code == "owner_channel_missing"


async def test_delivery_ack_and_suspicion_are_separate_audited_events_with_one_case(
    world: tuple[AsyncClient, IntegrationSettings],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, cfg = world
    auth = await login(client)
    async with session_factory() as db:
        await enable_policy(client, auth, db)
    live_without_owner_chat(cfg)
    cfg.telegram_allowed_chat_ids = [int(CONTACT_CHAT), OWNER_CHAT]
    cfg.family_owner_chats = {OWNER: OWNER_CHAT}
    tx = await evaluate(client, auth, "250000", uuid.uuid4())
    tid = uuid.UUID(tx["transaction_id"])
    adapter = FakeTelegramAdapter()
    assert await deliver_one(session_factory, adapter, cfg)
    assert len(adapter.messages) == 1
    ((chat, text, _),) = adapter.messages.values()
    assert chat == int(CONTACT_CHAT)
    assert "250" in text
    async with session_factory() as db:
        notice = await db.scalar(select(ContactNotification))
        assert notice is not None
        assert notice.message_id
        service = TrustedContactService(db, cfg)
        await service.callback(notice.id, int(CONTACT_CHAT), notice.message_id, "approve")
        await service.callback(notice.id, int(CONTACT_CHAT), notice.message_id, "suspect")
        nid, correlation = notice.id, notice.correlation_id
    async with session_factory() as db:
        events = list(
            await db.scalars(
                select(IntegrationAudit.event)
                .where(IntegrationAudit.correlation_id == correlation)
                .order_by(IntegrationAudit.created_at, IntegrationAudit.id)
            )
        )
    assert "FAMILY_APPROVAL_RECORDED" in events
    assert NotificationState.SUSPICION.value in events
    assert events.index("FAMILY_APPROVAL_RECORDED") < events.index(
        NotificationState.SUSPICION.value
    )
    for _ in range(3):
        await escalate_due(session_factory)
    assert (await counts(session_factory, tid))["cases"] == 1
    state = (await client.get(CHECK.format(tid), headers=auth)).json()
    assert state["second_confirmation"]["state"] == "suspicious"
    assert nid


async def test_every_jury_room_gets_exactly_one_consented_synthetic_guardian(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    from fastapi import FastAPI

    owner = uuid.uuid4()
    async with session_factory() as db:
        db.add(
            Account(
                id=owner,
                iin="900101300001",
                iban=make_kz_iban(f"{1:013d}"),
                phone="+77010000001",
                full_name="Synthetic Juror",
                device_id="jury-1",
                avg_tx_amount=Decimal("40000"),
            )
        )
        await db.commit()
    cfg = IntegrationSettings(
        enabled=True,
        environment="test",
        signing_key=SecretStr("x" * 40),
        telegram_mode="fake",
    )
    app = FastAPI()
    await install_jury_contact(app, session_factory, cfg, owner)
    assert app.state.jury_contact_available is True
    from app.integrations.models import TrustedContact

    async with session_factory() as db:
        contacts = list(
            await db.scalars(select(TrustedContact).where(TrustedContact.owner_id == owner))
        )
    assert len(contacts) == 1
    assert contacts[0].contact_consented_at is not None
    assert contacts[0].notifications_enabled is True
    assert cfg.approval_channel_status(owner, int(contacts[0].telegram_chat_id or 0)) == "ready"
    live = IntegrationSettings.model_construct(
        enabled=True, environment="test", telegram_mode="test"
    )
    with pytest.raises(ValueError, match="offline test adapter"):
        await install_jury_contact(FastAPI(), session_factory, live, owner)
