"""Approval chain, phone match, 24 h removal, code word and one 'scam' answer."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from aiogram.types import Update
from sqlalchemy import select

from app.db.base import utcnow
from app.integrations import bot_scan
from app.integrations.models import (
    ContactNotification,
    FamilyCodeWord,
    FamilyNotice,
    TrustedContact,
)
from app.integrations.scam_check import Language, ScamCheckRequest
from app.integrations.telegram import family
from app.integrations.telegram.bot import CODE_WORD, PHONE_ASK, PHONE_MISMATCH, PHONE_OK
from app.integrations.telegram.service import settle_due
from app.models import Transaction
from app.models.family_approval import FamilyApproval
from app.services.family_approval import approval_state, warn_circle
from tests.integrations.conftest import IntegrationWorld
from tests.integrations.test_bot_assistant import Chat
from tests.integrations.test_bot_assistant import chat as chat

ROOT = "/api/v1/trusted-contacts"
PHONE = "+7 701 555 12 34"


async def invite(iw: IntegrationWorld, **extra: Any) -> dict[str, Any]:
    response = await iw.client.post(ROOT, headers=iw.auth(), json={"owner_consent": True, **extra})
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


async def update(iw: IntegrationWorld, kind: str, chat_id: int, reference: str) -> Any:
    return await iw.client.post(
        f"{ROOT}/simulator/update",
        headers=iw.auth("simulator"),
        json={"kind": kind, "chat_id": chat_id, "reference": reference},
    )


async def join(iw: IntegrationWorld, chat_id: int) -> str:
    """Invite, bind and consent from one Telegram chat; returns the contact id."""
    token = (await invite(iw))["invitation_token"]
    contact_id: str = (await update(iw, "start", chat_id, token)).json()["resource_id"]
    assert (await update(iw, "consent", chat_id, contact_id)).status_code == 200
    return contact_id


async def contact(iw: IntegrationWorld, contact_id: str) -> TrustedContact:
    async with iw.factory() as db:
        row = await db.get(TrustedContact, uuid.UUID(contact_id))
        assert row is not None
        return row


async def notices(iw: IntegrationWorld, kind: str) -> list[FamilyNotice]:
    async with iw.factory() as db:
        return list(await db.scalars(select(FamilyNotice).where(FamilyNotice.kind == kind)))


async def test_first_person_needs_no_approval_but_the_next_one_does(iw: IntegrationWorld) -> None:
    first = await join(iw, 501)
    assert (await contact(iw, first)).state == "CONTACT_VERIFIED"
    second = await join(iw, 502)
    assert (await contact(iw, second)).state == "CONTACT_PENDING_CONSENT"
    [notice] = await notices(iw, "approve_new")
    assert str(notice.contact_id) == first
    assert await family.deliver_family(iw.factory, iw.adapter, iw.cfg)
    ((chat_id, _, _),) = iw.adapter.messages.values()
    assert chat_id == 501
    # Neither the newcomer nor a stranger can approve.
    for stranger in (502, 999):
        assert (await update(iw, "family_yes", stranger, str(notice.id))).status_code == 403
    done = await update(iw, "family_yes", 501, str(notice.id))
    assert done.status_code == 200
    assert (await contact(iw, second)).state == "CONTACT_VERIFIED"


async def test_refusal_removes_the_newcomer(iw: IntegrationWorld) -> None:
    await join(iw, 501)
    second = await join(iw, 502)
    [notice] = await notices(iw, "approve_new")
    assert (await update(iw, "family_no", 501, str(notice.id))).status_code == 200
    row = await contact(iw, second)
    assert row.state == "CONTACT_REVOKED"
    assert row.telegram_chat_id is None
    assert (await update(iw, "family_yes", 501, str(notice.id))).status_code == 409


async def test_five_people_at_most(iw: IntegrationWorld) -> None:
    for _ in range(5):
        await invite(iw)
    full = await iw.client.post(ROOT, headers=iw.auth(), json={"owner_consent": True})
    assert full.status_code == 409
    assert full.json()["detail"] == "contact_limit_reached"


async def test_removal_by_the_client_takes_24_hours_and_warns_the_others(
    iw: IntegrationWorld,
) -> None:
    first = await join(iw, 501)
    second = await join(iw, 502)
    [ask] = await notices(iw, "approve_new")
    await update(iw, "family_yes", 501, str(ask.id))
    removed = await iw.client.delete(f"{ROOT}/{second}", headers=iw.auth())
    assert removed.status_code == 200
    assert removed.json()["state"] == "CONTACT_VERIFIED"
    due = datetime.fromisoformat(removed.json()["revoke_at"].replace("Z", "+00:00"))
    assert timedelta(hours=23) < due.astimezone(UTC) - utcnow() <= timedelta(hours=24)
    [warning] = await notices(iw, "removal")
    assert str(warning.contact_id) == first
    async with iw.factory() as db:
        assert await settle_due(db) == 0
        row = await db.get(TrustedContact, uuid.UUID(second))
        assert row is not None
        row.revoke_at = utcnow() - timedelta(seconds=1)
        await db.commit()
        assert await settle_due(db) == 1
        await db.commit()
    gone = await contact(iw, second)
    assert gone.state == "CONTACT_REVOKED"
    assert gone.telegram_chat_id is None


async def test_withdrawing_own_consent_is_immediate(iw: IntegrationWorld) -> None:
    first = await join(iw, 501)
    assert (await update(iw, "revoke", 501, first)).status_code == 200
    assert (await contact(iw, first)).state == "CONTACT_REVOKED"


async def share(chat: Chat, phone: str, *, card_owner: int = 123) -> None:
    chat.counter += 1
    message = {
        "message_id": 30,
        "date": datetime.now(UTC),
        "chat": {"id": 123, "type": "private"},
        "from": {"id": 123, "is_bot": False, "first_name": "Synthetic"},
        "contact": {"phone_number": phone, "first_name": "S", "user_id": card_owner},
    }
    await chat.dp.feed_update(
        chat.bot, Update.model_validate({"update_id": 2000 + chat.counter, "message": message})
    )


async def test_bot_asks_for_the_phone_and_accepts_only_the_matching_own_card(
    iw: IntegrationWorld, chat: Chat
) -> None:
    created = await invite(iw, phone=PHONE)
    contact_id = created["contact"]["id"]
    await chat.feed(text="/start " + created["invitation_token"])
    assert chat.last.text == PHONE_ASK
    assert chat.last.reply_markup.keyboard[0][0].request_contact
    assert (await update(iw, "consent", 123, contact_id)).status_code == 409
    await share(chat, PHONE, card_owner=777)  # somebody else's card
    assert chat.last.text == PHONE_ASK
    await share(chat, "87015551234")
    assert chat.request.call_args_list[-2].args[1].text == PHONE_OK
    await chat.feed("consent:" + contact_id)
    row = await contact(iw, contact_id)
    assert row.state == "CONTACT_VERIFIED"
    assert row.phone_hash is not None
    assert "5551234" not in row.phone_hash


async def test_wrong_number_cancels_the_invitation(iw: IntegrationWorld, chat: Chat) -> None:
    created = await invite(iw, phone=PHONE)
    await chat.feed(text="/start " + created["invitation_token"])
    await share(chat, "+7 700 000 00 00")
    assert chat.last.text == PHONE_MISMATCH
    assert (await contact(iw, created["contact"]["id"])).state == "CONTACT_REVOKED"


async def test_codeword_command_and_reminder(iw: IntegrationWorld, chat: Chat) -> None:
    await chat.feed(text="/codeword")
    assert chat.last.text == CODE_WORD
    samples: tuple[tuple[Language, str], ...] = (
        ("ru", "Мама, срочно переведи деньги, я попал в аварию"),
        ("kk", "Анам, шұғыл ақша жіберші"),
    )
    for lang, text in samples:
        _, reply = bot_scan.check(ScamCheckRequest(text=text, language=lang))
        assert bot_scan.TEXT[lang]["code_word"] in reply
    _, plain = bot_scan.check(ScamCheckRequest(text="Мама, я дома", language="ru"))
    assert bot_scan.TEXT["ru"]["code_word"] not in plain


async def test_hint_is_shown_only_in_the_clients_own_chat(
    iw: IntegrationWorld, monkeypatch: pytest.MonkeyPatch, chat: Chat
) -> None:
    async with iw.factory() as db:
        db.add(FamilyCodeWord(owner_id=iw.owner.id, hint="Кличка первой собаки"))
        await db.commit()
    await chat.feed(text="/codeword")
    assert "собаки" not in chat.last.text


async def test_one_scam_answer_from_any_person_blocks_the_second_confirmation(
    iw: IntegrationWorld,
) -> None:
    first = await join(iw, 501)
    second = await join(iw, 502)
    [ask] = await notices(iw, "approve_new")
    await update(iw, "family_yes", 501, str(ask.id))
    held = await iw.transfer()
    transaction_id = uuid.UUID(str(held["transaction_id"]))
    async with iw.factory() as db:
        tx = await db.get(Transaction, transaction_id)
        assert tx is not None
        assert tx.cooling_until is not None
        expires = tx.cooling_until + timedelta(minutes=30)
        db.add(
            FamilyApproval(
                transaction_id=tx.id,
                contact_id=uuid.UUID(first),
                recipient_id=tx.recipient_id,
                recipient_label="Demo",
                amount=tx.amount,
                currency=tx.currency,
                expires_at=expires,
            )
        )
        await warn_circle(db, tx, uuid.UUID(first), expires)
        await db.commit()
        other = (
            await db.scalars(
                select(ContactNotification).where(
                    ContactNotification.contact_id == uuid.UUID(second)
                )
            )
        ).one()
        other.state = "SUSPICION_REPORTED"
        await db.commit()
        state, _ = await approval_state(db, tx, utcnow(), required=True)
    assert state == "suspicious"
