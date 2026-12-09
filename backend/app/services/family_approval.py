"""A second participant may confirm only the terms of one customer-authorized transfer."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.audit import record
from app.integrations.config import IntegrationSettings
from app.integrations.models import ContactNotification, TrustedContact
from app.integrations.telegram.schemas import ContactState, NotificationState
from app.models.entities import Transaction, TransactionStatus
from app.models.family_approval import FamilyApproval, FamilyApprovalPolicy
from app.services import explain

if TYPE_CHECKING:
    from app.services.antifraud import Evaluation

MIN_AMOUNT = Decimal("250000")
APPROVAL_WINDOW = timedelta(minutes=30)
REQUIRED = "FAMILY_APPROVAL_REQUIRED"


def active(policy: FamilyApprovalPolicy | None, now: datetime) -> bool:
    return policy is not None and (policy.disable_at is None or policy.disable_at > now)


def hold_for_approval(ev: Evaluation) -> Evaluation:
    from app.services.antifraud import COOLING_OFF_THRESHOLD, RiskReason

    score = max(ev.score, COOLING_OFF_THRESHOLD)
    reason = RiskReason(
        REQUIRED,
        "policy",
        score - ev.score,
        "Жаңа алушыға ірі аударым жасау үшін сіз таңдаған жақыныңыздың растауы қажет.",
        "Для крупного перевода новому получателю требуется подтверждение выбранного вами близкого.",
    )
    kk, ru = (
        (ev.headline_kk, ev.headline_ru)
        if ev.decision == TransactionStatus.COOLING_OFF
        else explain.headline(TransactionStatus.COOLING_OFF, minutes=ev.cooling_off_minutes)
    )
    return replace(
        ev,
        decision=TransactionStatus.COOLING_OFF,
        score=score,
        reasons=[*ev.reasons, reason],
        headline_kk=kk,
        headline_ru=ru,
    )


async def delivery_ready(
    session: AsyncSession,
    cfg: IntegrationSettings | None,
    policy: FamilyApprovalPolicy,
    owner: uuid.UUID,
) -> bool:
    """True only when a second-confirmation message could really be delivered.

    Without settings (legacy callers) the previous behaviour is kept. In live Telegram
    test mode the owner's own chat must be configured, mirroring the worker's gate, so
    an undeliverable notification is never queued.
    """
    if cfg is None:
        return True
    contact = await session.get(TrustedContact, policy.contact_id)
    if (
        contact is None
        or contact.owner_id != owner
        or contact.state != ContactState.VERIFIED
        or not contact.contact_consented_at
        or not contact.notifications_enabled
    ):
        return False
    if cfg.telegram_mode != "test":
        return True
    chat = contact.telegram_chat_id
    return bool(chat and chat.isdecimal() and cfg.approval_chat_allowed(owner, int(chat)))


async def queue_approval(
    session: AsyncSession,
    tx: Transaction,
    policy: FamilyApprovalPolicy,
    recipient_label: str,
    *,
    deliver: bool = True,
) -> None:
    """Persist the approval requirement; queue a message only when it can be delivered.

    The transfer stays held either way: without a confirmed approval it is never released.
    """
    assert tx.cooling_until is not None
    expires = tx.cooling_until + APPROVAL_WINDOW
    session.add(
        FamilyApproval(
            transaction_id=tx.id,
            contact_id=policy.contact_id,
            recipient_id=tx.recipient_id,
            recipient_label=recipient_label,
            amount=tx.amount,
            currency=tx.currency,
            expires_at=expires,
        )
    )
    if deliver:
        notice = ContactNotification(
            owner_id=tx.sender_id,
            contact_id=policy.contact_id,
            transaction_id=tx.id,
            expires_at=expires,
            state=NotificationState.QUEUED,
        )
        session.add(notice)
        await session.flush()
        record(session, tx.sender_id, notice.id, notice.correlation_id, notice.state)
    else:
        await session.flush()
    await warn_circle(session, tx, policy.contact_id, expires)


async def warn_circle(
    session: AsyncSession, tx: Transaction, chosen: uuid.UUID, expires: datetime
) -> None:
    """The other trusted people get a plain alert, so any of them can say it is a scam."""
    confirmer = await session.get(TrustedContact, chosen)
    people = await session.scalars(
        select(TrustedContact).where(
            TrustedContact.owner_id == tx.sender_id,
            TrustedContact.id != chosen,
            TrustedContact.state == ContactState.VERIFIED,
            TrustedContact.contact_consented_at.is_not(None),
            TrustedContact.notifications_enabled.is_(True),
            TrustedContact.telegram_chat_id.is_not(None),
        )
    )
    for person in people:
        if confirmer is not None and person.telegram_chat_id == confirmer.telegram_chat_id:
            continue
        notice = ContactNotification(
            owner_id=tx.sender_id,
            contact_id=person.id,
            transaction_id=tx.id,
            expires_at=expires,
            state=NotificationState.QUEUED,
        )
        session.add(notice)
        await session.flush()
        record(session, tx.sender_id, notice.id, notice.correlation_id, notice.state)


def matches_terms(approval: FamilyApproval, tx: Transaction) -> bool:
    return (
        approval.transaction_id == tx.id
        and approval.amount == tx.amount
        and approval.recipient_id == tx.recipient_id
        and approval.currency == tx.currency
    )


async def approval_state(
    session: AsyncSession,
    tx: Transaction,
    now: datetime,
    *,
    required: bool,
    releasing: bool = False,
) -> tuple[str, datetime | None]:
    approval = await session.get(FamilyApproval, tx.id)
    if approval is None:
        return ("unavailable" if required else "none"), None
    if tx.status != TransactionStatus.COOLING_OFF:
        return "closed", approval.expires_at
    if not matches_terms(approval, tx):
        return "unavailable", None
    if now >= approval.expires_at:
        return "expired", approval.expires_at
    # One trusted person calling it a scam is enough, whoever was chosen to confirm.
    suspected = await session.scalar(
        select(ContactNotification.id)
        .where(
            ContactNotification.transaction_id == tx.id,
            ContactNotification.owner_id == tx.sender_id,
            ContactNotification.state == NotificationState.SUSPICION,
        )
        .limit(1)
    )
    if suspected is not None:
        return "suspicious", approval.expires_at
    query = select(TrustedContact).where(TrustedContact.id == approval.contact_id)
    if releasing:
        query = query.with_for_update(read=True).execution_options(populate_existing=True)
    contact = await session.scalar(query)
    if (
        contact is None
        or contact.owner_id != tx.sender_id
        or contact.state != ContactState.VERIFIED
        or not contact.contact_consented_at
        or not contact.notifications_enabled
    ):
        return "unavailable", approval.expires_at
    notice = await session.scalar(
        select(ContactNotification.state).where(
            ContactNotification.transaction_id == tx.id,
            ContactNotification.owner_id == tx.sender_id,
            ContactNotification.contact_id == approval.contact_id,
        )
    )
    if notice == NotificationState.SUSPICION:
        return "suspicious", approval.expires_at
    if notice not in (
        NotificationState.QUEUED,
        NotificationState.SENT,
        NotificationState.ACKNOWLEDGED,
    ):
        return "unavailable", approval.expires_at
    if approval.approved_at:
        return (
            "unavailable" if notice == NotificationState.QUEUED else "confirmed"
        ), approval.expires_at
    return "pending", approval.expires_at
