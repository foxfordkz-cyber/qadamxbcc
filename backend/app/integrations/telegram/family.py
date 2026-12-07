"""Rules that make the trusted circle hard to hijack."""

import asyncio
import hashlib
import hmac
import re
import uuid
from datetime import timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.integrations.config import IntegrationSettings
from app.integrations.models import FamilyNotice, TrustedContact
from app.integrations.telegram.adapter import ChoiceAdapter, TelegramAdapter
from app.integrations.telegram.schemas import ContactState

REMOVAL_DELAY: Final = timedelta(hours=24)
APPROVAL_TTL: Final = timedelta(hours=24)

TEXTS: Final[dict[str, dict[str, str]]] = {
    "ru": {
        "approve_new": "Saq Bol · Круг доверия\nВ круг вашего близкого хотят добавить нового "
        "человека. Сначала созвонитесь с близким по известному вам номеру. Если он не знает "
        "об этом, откажите.",
        "removal": "Saq Bol · Круг доверия\nВаш близкий убирает одного человека из круга "
        "доверия. Изменение вступит в силу через 24 часа. Если это неожиданно, позвоните ему.",
        "yes": "Одобряю",
        "no": "Отказать",
    },
    "kk": {
        "approve_new": "Saq Bol · Сенім тобы\nЖақыныңыздың тобына жаңа адам қосқысы келеді. "
        "Алдымен өзіңіз білетін нөмірмен жақыныңызға хабарласыңыз. Ол бұл туралы білмесе, "
        "бас тартыңыз.",
        "removal": "Saq Bol · Сенім тобы\nЖақыныңыз бір адамды сенім тобынан шығарып жатыр. "
        "Өзгеріс 24 сағаттан кейін күшіне енеді. Бұл күтпеген болса, оған қоңырау шалыңыз.",
        "yes": "Мақұлдаймын",
        "no": "Бас тарту",
    },
}


def phone_digits(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    elif len(digits) == 10:
        digits = "7" + digits
    return digits


def phone_hash(cfg: IntegrationSettings, value: str) -> str:
    key = cfg.signing_key.get_secret_value().encode()
    return hmac.new(
        key, b"family-phone\0" + phone_digits(value).encode(), hashlib.sha256
    ).hexdigest()


async def others(session: AsyncSession, subject: TrustedContact) -> list[TrustedContact]:
    """Verified people of the same client, on a different chat than the subject."""
    rows = await session.scalars(
        select(TrustedContact)
        .where(
            TrustedContact.owner_id == subject.owner_id,
            TrustedContact.id != subject.id,
            TrustedContact.state == ContactState.VERIFIED,
            TrustedContact.contact_consented_at.is_not(None),
            TrustedContact.telegram_chat_id.is_not(None),
        )
        .order_by(TrustedContact.created_at, TrustedContact.id)
    )
    return [r for r in rows if r.telegram_chat_id != subject.telegram_chat_id]


async def notify(
    session: AsyncSession, subject: TrustedContact, people: list[TrustedContact], kind: str
) -> None:
    for person in people:
        prior = await session.scalar(
            select(FamilyNotice.id).where(
                FamilyNotice.contact_id == person.id,
                FamilyNotice.subject_id == subject.id,
                FamilyNotice.kind == kind,
            )
        )
        if prior is None:
            session.add(FamilyNotice(contact_id=person.id, subject_id=subject.id, kind=kind))


async def finalize_removals(session: AsyncSession, owner: uuid.UUID | None = None) -> int:
    """Apply removals whose 24 hours have passed. Safe to call from anywhere."""
    from app.integrations.telegram.service import erase

    query = select(TrustedContact).where(
        TrustedContact.removal_at <= utcnow(), TrustedContact.state != ContactState.REVOKED
    )
    if owner is not None:
        query = query.where(TrustedContact.owner_id == owner)
    rows = list(await session.scalars(query.with_for_update().limit(100)))
    for row in rows:
        await erase(session, row)
    if rows:
        await session.commit()
    return len(rows)


async def deliver_family(
    factory: async_sessionmaker[AsyncSession], adapter: TelegramAdapter, cfg: IntegrationSettings
) -> bool:
    if not cfg.enabled or cfg.telegram_mode == "disabled":
        return False
    async with factory() as session:
        row = await session.scalar(
            select(FamilyNotice)
            .where(FamilyNotice.state == "queued")
            .order_by(FamilyNotice.created_at, FamilyNotice.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if row is None:
            return False
        person = await session.get(TrustedContact, row.contact_id)
        if (
            person is None
            or person.state != ContactState.VERIFIED
            or not person.telegram_chat_id
            or not isinstance(adapter, ChoiceAdapter)
        ):
            row.state = "failed"
            await session.commit()
            return True
        text = TEXTS[person.language]
        buttons = (
            [(text["yes"], f"family_yes:{row.id}"), (text["no"], f"family_no:{row.id}")]
            if row.kind == "approve_new"
            else []
        )
        try:
            async with asyncio.timeout(cfg.adapter_timeout_seconds):
                row.message_id = await adapter.send_choice(
                    int(person.telegram_chat_id), text[row.kind], row.id, buttons
                )
            row.state = "sent"
        except Exception:  # isolation boundary: no provider text is stored
            row.state = "failed"
        await session.commit()
        return True
