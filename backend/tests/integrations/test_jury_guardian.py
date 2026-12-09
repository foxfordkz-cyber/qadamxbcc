"""Stage jury guardians: consent, cap, expiry with erasure, and exactly one SOC case."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.db.base import utcnow
from app.integrations.cases.models import FraudCase
from app.integrations.errors import IntegrationError
from app.integrations.models import ContactNotification, TrustedContact
from app.integrations.telegram import jury
from app.integrations.telegram.schemas import ContactState, NotificationState
from app.integrations.telegram.service import TrustedContactService, settle_due
from app.mobile_gateway.hold_review import escalate_due
from tests.integrations.conftest import IntegrationWorld
from tests.integrations.test_trusted_contacts import callback


async def open_link(iw: IntegrationWorld) -> str:
    payload, _ = await jury.issue_token(iw.redis, iw.owner.id)
    return payload


async def guest(iw: IntegrationWorld, payload: str, chat: int, name: str = "Айгерим") -> str:
    """The guest opens the link in Telegram and presses «Согласен»."""
    async with iw.factory() as session:
        row = await jury.join(session, iw.redis, payload, chat, name, "ru")
        contact_id = str(row.id)
    async with iw.factory() as session:
        await TrustedContactService(session, iw.cfg).consent(uuid.UUID(contact_id), chat)
    return contact_id


async def test_nothing_is_sent_before_the_guest_consents(iw: IntegrationWorld) -> None:
    payload = await open_link(iw)
    async with iw.factory() as session:
        row = await jury.join(session, iw.redis, payload, 9001, "  Айгерим  ", "ru")
        assert row.state == ContactState.PENDING
        assert row.contact_consented_at is None
        assert row.alias == "Айгерим"  # first name only
        contact_id = row.id
    await iw.transfer()
    assert await jury.sweep(iw.factory, iw.cfg) == 0  # pending guest: no notice queued

    async with iw.factory() as session:
        await TrustedContactService(session, iw.cfg).consent(contact_id, 9001)
    assert await jury.sweep(iw.factory, iw.cfg) == 1
    assert await jury.delivery_chats(iw.factory) == {9001}
    async with iw.factory() as session:
        state = (await session.get(TrustedContact, contact_id)).state  # type: ignore[union-attr]
        assert state == ContactState.VERIFIED  # no family approval step for stage guardians


async def test_revoked_or_unknown_links_are_refused(iw: IntegrationWorld) -> None:
    payload = await open_link(iw)
    await guest(iw, payload, 9001)
    async with iw.factory() as session:
        assert await jury.revoke(session, iw.redis, iw.owner.id) == 1
    async with iw.factory() as session:
        with pytest.raises(IntegrationError):
            await jury.join(session, iw.redis, payload, 9002, "Марат", "ru")
        with pytest.raises(IntegrationError):
            await jury.join(session, iw.redis, "jury_" + "A" * 22, 9003, "Марат", "ru")
    async with iw.factory() as session:
        assert await jury.active(session, iw.owner.id) == []
    assert await jury.delivery_chats(iw.factory) == set()


async def test_ten_guests_at_most_and_the_same_chat_counts_once(iw: IntegrationWorld) -> None:
    payload = await open_link(iw)
    first = await guest(iw, payload, 9000)
    assert await guest(iw, payload, 9000) == first  # scanning twice is the same guardian
    for chat in range(9001, 9010):
        await guest(iw, payload, chat)
    async with iw.factory() as session:
        assert len(await jury.active(session, iw.owner.id)) == jury.LIMIT
        with pytest.raises(IntegrationError) as refused:
            await jury.join(session, iw.redis, payload, 9999, "Лишний", "ru")
        assert refused.value.code == "jury_limit_reached"
    # The client's own guardian limit is untouched by the stage guests.
    contacts = await iw.client.get("/api/v1/trusted-contacts", headers=iw.auth())
    assert contacts.json()["contacts"] == []


async def test_expiry_erases_personal_data(iw: IntegrationWorld) -> None:
    payload = await open_link(iw)
    contact_id = await guest(iw, payload, 9001, "Айгерим")
    async with iw.factory() as session:
        row = await session.get(TrustedContact, uuid.UUID(contact_id))
        assert row is not None
        assert row.revoke_at is not None
        assert timedelta(hours=23) < row.revoke_at - utcnow() <= timedelta(hours=24)
        row.revoke_at = utcnow() - timedelta(seconds=1)  # the 24 hours are over
        await session.commit()
        await settle_due(session)
        await session.commit()
    async with iw.factory() as session:
        row = await session.get(TrustedContact, uuid.UUID(contact_id))
        assert row is not None
        assert (row.state, row.alias, row.telegram_chat_id) == (ContactState.REVOKED, "", None)
    await iw.transfer()
    assert await jury.sweep(iw.factory, iw.cfg) == 0
    assert await jury.delivery_chats(iw.factory) == set()


async def test_every_guest_gets_the_alert_and_the_first_suspicion_opens_one_case(
    iw: IntegrationWorld,
) -> None:
    payload = await open_link(iw)
    chats = (9001, 9002, 9003)
    for chat in chats:
        await guest(iw, payload, chat)
    await iw.transfer()
    assert await jury.sweep(iw.factory, iw.cfg) == 3
    assert await jury.sweep(iw.factory, iw.cfg) == 0  # a second pass adds nothing
    while await iw.deliver():
        pass
    assert sorted(chat for chat, _, _ in iw.adapter.messages.values()) == list(chats)
    assert len({text for _, text, _ in iw.adapter.messages.values()}) == 1  # same alert for all

    async with iw.factory() as session:
        notices = list((await session.scalars(select(ContactNotification))).all())
    by_chat = {}
    for notice in notices:
        async with iw.factory() as session:
            contact = await session.get(TrustedContact, notice.contact_id)
            assert contact is not None
            by_chat[int(contact.telegram_chat_id or 0)] = notice
    for chat, action in ((9001, "ack"), (9002, "suspect"), (9003, "suspect")):
        notice = by_chat[chat]
        assert notice.message_id is not None
        status = await callback(iw.client, iw, str(notice.id), action, chat, notice.message_id)
        assert status == 200

    async with iw.factory() as session:
        states = sorted(n.state for n in (await session.scalars(select(ContactNotification))).all())
    assert states == sorted(
        [NotificationState.ACKNOWLEDGED, NotificationState.SUSPICION, NotificationState.SUSPICION]
    )  # every answer is logged on its own notification
    await escalate_due(iw.factory)
    await escalate_due(iw.factory)
    async with iw.factory() as session:
        assert await session.scalar(select(func.count()).select_from(FraudCase)) == 1


async def test_silent_guests_never_open_a_case(iw: IntegrationWorld) -> None:
    payload = await open_link(iw)
    await guest(iw, payload, 9001)
    await iw.transfer()
    await jury.sweep(iw.factory, iw.cfg)
    while await iw.deliver():
        pass
    async with iw.factory() as session:
        for notice in (await session.scalars(select(ContactNotification))).all():
            notice.expires_at = utcnow() - timedelta(minutes=1)
        await session.commit()
    await escalate_due(iw.factory)
    async with iw.factory() as session:
        assert await session.scalar(select(func.count()).select_from(FraudCase)) == 0
