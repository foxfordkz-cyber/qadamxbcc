"""Removing or silencing a consented guardian waits 24 hours and the guardian is told at once."""

import uuid
from datetime import timedelta

from sqlalchemy import select

from app.db.base import utcnow
from app.integrations.models import ContactNotification, IntegrationAudit, TrustedContact
from app.integrations.telegram.service import TrustedContactService
from app.integrations.telegram.worker import deliver_contact_change, settle_contacts
from tests.integrations.conftest import IntegrationWorld

ROOT = "/api/v1/trusted-contacts"


async def audit_events(iw: IntegrationWorld, contact: str) -> list[str]:
    async with iw.factory() as session:
        rows = await session.scalars(
            select(IntegrationAudit.event)
            .where(IntegrationAudit.resource_id == uuid.UUID(contact))
            .order_by(IntegrationAudit.created_at)
        )
        return list(rows)


async def stored(iw: IntegrationWorld, contact: str) -> TrustedContact:
    async with iw.factory() as session:
        row = await session.get(TrustedContact, uuid.UUID(contact))
        assert row is not None
        return row


async def test_owner_removal_waits_a_day_and_the_guardian_is_told(iw: IntegrationWorld) -> None:
    contact = await iw.verified()
    response = await iw.client.delete(f"{ROOT}/{contact}", headers=iw.auth())
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "CONTACT_VERIFIED"
    due = (await stored(iw, contact)).revoke_at
    assert due is not None
    assert timedelta(hours=23, minutes=59) < due - utcnow() <= timedelta(hours=24)
    # Repeating the request neither moves the deadline nor queues a second notice.
    again = await iw.client.delete(f"{ROOT}/{contact}", headers=iw.auth())
    assert again.json()["revoke_at"] == body["revoke_at"]
    assert (await audit_events(iw, contact)).count("CONTACT_REVOCATION_SCHEDULED") == 1

    assert await deliver_contact_change(iw.factory, iw.adapter, iw.cfg)
    assert not await deliver_contact_change(iw.factory, iw.adapter, iw.cfg)
    (chat, text, language), *_ = iw.adapter.messages.values()
    assert chat == 123
    assert language == "ru"
    assert "убрать вас из доверенных контактов" in text
    assert "через 24 часа" in text
    assert (await stored(iw, contact)).change_notice == "sent"

    # During the wait the guardian still receives alerts about held transfers.
    queued = await iw.queue(contact)
    assert await iw.deliver()
    assert uuid.UUID(str(queued["id"])) in iw.adapter.messages


async def test_removal_takes_effect_after_a_day_and_withdraws_queued_alerts(
    iw: IntegrationWorld,
) -> None:
    contact = await iw.verified()
    queued = await iw.queue(contact)
    assert (await iw.client.delete(f"{ROOT}/{contact}", headers=iw.auth())).status_code == 200
    async with iw.factory() as session:
        row = await session.get(TrustedContact, uuid.UUID(contact))
        assert row is not None
        row.revoke_at = utcnow() - timedelta(seconds=1)
        await session.commit()
    assert await settle_contacts(iw.factory) == 1
    row = await stored(iw, contact)
    assert row.state == "CONTACT_REVOKED"
    assert row.telegram_chat_id is None
    assert row.revoke_at is None
    async with iw.factory() as session:
        notice = await session.get(ContactNotification, uuid.UUID(str(queued["id"])))
        assert notice is not None
        assert notice.state == "CONTACT_REVOKED"
    assert await settle_contacts(iw.factory) == 0
    listing = (await iw.client.get(ROOT, headers=iw.auth())).json()
    assert listing["state"] == "CONTACT_NOT_CONFIGURED"


async def test_owner_can_keep_the_guardian_before_the_day_is_over(iw: IntegrationWorld) -> None:
    contact = await iw.verified()
    await iw.client.delete(f"{ROOT}/{contact}", headers=iw.auth())
    kept = await iw.client.post(f"{ROOT}/{contact}/keep", headers=iw.auth())
    assert kept.status_code == 200
    assert kept.json()["revoke_at"] is None
    assert kept.json()["state"] == "CONTACT_VERIFIED"
    # The notice had not gone out yet, so the guardian is not told about a cancelled change.
    assert (await stored(iw, contact)).change_notice is None
    assert not await deliver_contact_change(iw.factory, iw.adapter, iw.cfg)
    assert "CONTACT_CHANGE_CANCELLED" in await audit_events(iw, contact)
    other = await iw.client.post(f"{ROOT}/{contact}/keep", headers=iw.auth(subject=iw.recipient.id))
    assert other.status_code == 404


async def test_silencing_a_guardian_waits_like_removal(iw: IntegrationWorld) -> None:
    contact = await iw.verified("kk")
    path = f"{ROOT}/{contact}/preferences"
    body = {"alias": "Апа", "notifications_enabled": False, "language": "kk"}
    muted = (await iw.client.patch(path, headers=iw.auth(), json=body)).json()
    assert muted["notifications_enabled"] is True
    assert muted["mute_at"]
    assert muted["alias"] == "Апа"
    assert await deliver_contact_change(iw.factory, iw.adapter, iw.cfg)
    (_, text, language), *_ = iw.adapter.messages.values()
    assert language == "kk"
    assert "хабарламаларды сізге өшіруді сұрады" in text
    assert "24 сағаттан кейін" in text
    # Switching notifications back on cancels the pending silence.
    restored = await iw.client.patch(
        path, headers=iw.auth(), json={**body, "notifications_enabled": True}
    )
    assert restored.json()["mute_at"] is None
    assert restored.json()["notifications_enabled"] is True
    await iw.client.patch(path, headers=iw.auth(), json=body)
    await iw.elapse_change(contact)
    row = await stored(iw, contact)
    assert row.notifications_enabled is False
    assert row.state == "CONTACT_VERIFIED"
    events = await audit_events(iw, contact)
    assert events.count("CONTACT_MUTE_SCHEDULED") == 2
    assert "CONTACT_MUTE_CANCELLED" in events
    assert "CONTACT_NOTIFICATIONS_DISABLED" in events


async def test_unconfirmed_invitation_and_guardian_leaving_are_immediate(
    iw: IntegrationWorld,
) -> None:
    invite = await iw.invite()
    pending = str(invite["contact"]["id"])  # type: ignore[index]
    removed = await iw.client.delete(f"{ROOT}/{pending}", headers=iw.auth())
    assert removed.json()["state"] == "CONTACT_REVOKED"

    contact = await iw.verified()
    async with iw.factory() as session:
        row = await TrustedContactService(session, iw.cfg).revoke(uuid.UUID(contact), chat_id=123)
        assert row.state == "CONTACT_REVOKED"
    assert not await deliver_contact_change(iw.factory, iw.adapter, iw.cfg)
    assert not iw.adapter.messages


async def test_listing_applies_a_due_removal_without_the_worker(iw: IntegrationWorld) -> None:
    contact = await iw.verified()
    await iw.client.delete(f"{ROOT}/{contact}", headers=iw.auth())
    async with iw.factory() as session:
        row = await session.get(TrustedContact, uuid.UUID(contact))
        assert row is not None
        row.revoke_at = utcnow() - timedelta(seconds=1)
        row.change_notice = None
        await session.commit()
    listing = (await iw.client.get(ROOT, headers=iw.auth())).json()
    assert listing["contacts"][0]["state"] == "CONTACT_REVOKED"
    tx = await iw.transfer()
    late = await iw.client.post(
        f"{ROOT}/transactions/{tx['transaction_id']}/notifications",
        headers=iw.auth(),
        json={"contact_id": contact},
    )
    assert late.status_code == 409
