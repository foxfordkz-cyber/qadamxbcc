"""Temporary jury guardians: a presenter shows a QR, the audience opts in as stage guardians.

A guardian here is an ordinary ``TrustedContact`` flagged ``is_jury``, so the real alert chain
(notice, two buttons, suspicion -> one SOC case) is exercised unchanged. What differs is the
guard rails: an explicit consent, a hard cap, a 24 hour life after which the row keeps no
personal data, and a token the presenter can revoke at any time.
"""

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.config import IntegrationSettings
from app.integrations.errors import IntegrationError
from app.integrations.models import ContactNotification, TrustedContact
from app.integrations.telegram.schemas import ContactState
from app.integrations.telegram.service import TrustedContactService, revoke_now
from app.models import Account, Transaction, TransactionStatus

LIMIT = 10
TTL = timedelta(hours=24)  # a guest's personal data lives this long after joining
LINK_TTL = timedelta(days=365)  # the QR itself is a standing link; guests cap at LIMIT
PAYLOAD_PREFIX = "jury_"
PAYLOAD_PATTERN = r"jury_[A-Za-z0-9_-]{22}"
TOKEN_KEY = "bcc:jury-guardian:token:"
OWNER_KEY = "bcc:jury-guardian:owner:"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _text(value: bytes | str) -> str:
    return value.decode() if isinstance(value, bytes) else value


async def issue_token(redis: Redis, owner: uuid.UUID) -> tuple[str, datetime]:
    """A new link for this client; earlier links stay valid until they expire or are revoked."""
    token = secrets.token_urlsafe(16)  # 22 URL-safe characters
    seconds = int(LINK_TTL.total_seconds())
    digest = _digest(token)
    await redis.set(TOKEN_KEY + digest, str(owner), ex=seconds)
    await redis.sadd(OWNER_KEY + str(owner), digest)
    await redis.expire(OWNER_KEY + str(owner), seconds)
    return PAYLOAD_PREFIX + token, utcnow() + LINK_TTL


async def revoke(session: AsyncSession, redis: Redis, owner: uuid.UUID) -> int:
    """Kill every link of this client and drop every jury guardian right away."""
    digests = await redis.smembers(OWNER_KEY + str(owner))
    for digest in digests:
        await redis.delete(TOKEN_KEY + _text(digest))
    await redis.delete(OWNER_KEY + str(owner))
    rows = (
        await session.scalars(
            select(TrustedContact)
            .where(
                TrustedContact.owner_id == owner,
                TrustedContact.is_jury.is_(True),
                TrustedContact.state != ContactState.REVOKED,
            )
            .with_for_update()
        )
    ).all()
    for row in rows:
        await revoke_now(session, row)
    await session.commit()
    return len(rows)


async def active(session: AsyncSession, owner: uuid.UUID) -> list[TrustedContact]:
    return list(
        (
            await session.scalars(
                select(TrustedContact).where(
                    TrustedContact.owner_id == owner,
                    TrustedContact.is_jury.is_(True),
                    TrustedContact.state != ContactState.REVOKED,
                )
            )
        ).all()
    )


async def join(
    session: AsyncSession,
    redis: Redis,
    payload: str,
    chat_id: int,
    first_name: str,
    language: str,
) -> TrustedContact:
    """Register the person who opened the link; consent is a separate, explicit step."""
    if not payload.startswith(PAYLOAD_PREFIX):
        raise IntegrationError(409, "invalid_expired_or_revoked_token")
    raw = await redis.get(TOKEN_KEY + _digest(payload[len(PAYLOAD_PREFIX) :]))
    if raw is None:
        raise IntegrationError(409, "invalid_expired_or_revoked_token")
    owner = uuid.UUID(_text(raw))
    # Serialize per client so the cap holds under concurrent scans.
    account = await session.scalar(
        select(Account).where(Account.id == owner).with_for_update(key_share=True)
    )
    if account is None:
        raise IntegrationError(404, "owner_not_found")
    current = await active(session, owner)
    for row in current:
        if row.telegram_chat_id == str(chat_id):
            return row  # opening the link twice never creates a second guardian
    if len(current) >= LIMIT:
        raise IntegrationError(409, "jury_limit_reached")
    now = utcnow()
    contact = TrustedContact(
        id=uuid.uuid4(),
        owner_id=owner,
        language="kk" if language == "kk" else "ru",
        alias=first_name.strip()[:40],  # first name only: the sole personal data kept
        is_jury=True,
        state=ContactState.PENDING,
        invitation_expires_at=now + TTL,
        revoke_at=now + TTL,  # the worker's settle step then erases the row's personal data
        telegram_chat_id=str(chat_id),
    )
    session.add(contact)
    record(session, owner, contact.id, contact.id, "CONTACT_PENDING_CONSENT")
    await session.commit()
    return contact


async def is_jury_chat(factory: async_sessionmaker[AsyncSession], chat_id: int) -> bool:
    async with factory() as session:
        return bool(
            await session.scalar(
                select(
                    exists().where(
                        TrustedContact.is_jury.is_(True),
                        TrustedContact.telegram_chat_id == str(chat_id),
                        TrustedContact.state != ContactState.REVOKED,
                    )
                )
            )
        )


async def is_contact_chat(factory: async_sessionmaker[AsyncSession], chat_id: int) -> bool:
    """A chat bound to any live guardian (family or jury) through a client-issued invitation."""
    async with factory() as session:
        return bool(
            await session.scalar(
                select(
                    exists().where(
                        TrustedContact.telegram_chat_id == str(chat_id),
                        TrustedContact.state != ContactState.REVOKED,
                    )
                )
            )
        )


async def valid_invitation(factory: async_sessionmaker[AsyncSession], token: str) -> bool:
    """An unexpired, unused family invitation: the only key that opens the bot to a new chat."""
    digest = hashlib.sha256(token.encode()).hexdigest()
    async with factory() as session:
        return bool(
            await session.scalar(
                select(
                    exists().where(
                        TrustedContact.invitation_hash == digest,
                        TrustedContact.state == ContactState.PENDING,
                        TrustedContact.telegram_chat_id.is_(None),
                        TrustedContact.invitation_expires_at > utcnow(),
                    )
                )
            )
        )


async def delivery_chats(factory: async_sessionmaker[AsyncSession]) -> set[int]:
    """Consented guardian chats (family or jury) the bot may write outside the allowlist."""
    async with factory() as session:
        rows = await session.scalars(
            select(TrustedContact.telegram_chat_id).where(
                TrustedContact.state == ContactState.VERIFIED,
                TrustedContact.contact_consented_at.is_not(None),
                TrustedContact.telegram_chat_id.is_not(None),
            )
        )
        return {int(chat) for chat in rows if chat and chat.isdecimal()}


async def sweep(factory: async_sessionmaker[AsyncSession], cfg: IntegrationSettings) -> int:
    """Queue the same alert for every consented jury guardian of a client with a live hold."""
    now = utcnow()
    async with factory() as session:
        pairs = (
            await session.execute(
                select(TrustedContact.id, TrustedContact.owner_id, Transaction.id)
                .join(Transaction, Transaction.sender_id == TrustedContact.owner_id)
                .where(
                    TrustedContact.is_jury.is_(True),
                    TrustedContact.state == ContactState.VERIFIED,
                    TrustedContact.contact_consented_at.is_not(None),
                    TrustedContact.notifications_enabled.is_(True),
                    Transaction.status == TransactionStatus.COOLING_OFF,
                    Transaction.cooling_until > now,
                    ~exists().where(
                        ContactNotification.contact_id == TrustedContact.id,
                        ContactNotification.transaction_id == Transaction.id,
                    ),
                )
                .limit(50)
            )
        ).all()
    queued = 0
    for contact_id, owner, tx_id in pairs:
        async with factory() as session:
            try:
                await TrustedContactService(session, cfg).enqueue(owner, tx_id, contact_id)
                queued += 1
            except IntegrationError:
                await session.rollback()
    return queued
