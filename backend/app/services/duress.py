"""Silent duress hold.

A transfer confirmed with the duress PIN looks like an ordinary success to the client:
same response shape, same receipt, balance debited. Internally the money never moves.
The transfer is blocked, a top-priority SOC incident opens, the consented trusted contact
gets a quiet Telegram alert, and the money returns by itself after ``RETURN_AFTER``.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.cases.hold_case import open_hold_case
from app.integrations.cases.models import FraudCase
from app.integrations.models import ContactNotification, TrustedContact
from app.integrations.telegram.schemas import NotificationState
from app.models import RiskEvent, Transaction, TransactionStatus
from app.schemas.transfers import TransferEvaluateResponse
from app.services import explain, transfer_receipts
from app.services.duress_pin import RETURN_AFTER

__all__ = ["RETURN_AFTER", "calm_response", "open_incident", "return_due", "return_now"]

# Reasons that would tell an onlooker the transfer is not what it seems.
HIDDEN_CODES = frozenset({"DURESS_SIGNAL", "DURESS_RETURNED"})


def held(tx: Transaction) -> bool:
    return tx.duress_state == "held"


def calm_response(response: TransferEvaluateResponse) -> TransferEvaluateResponse:
    """The response of an ordinary approved transfer. Nothing about duress survives."""
    kk, ru = explain.HEADLINES[TransactionStatus.APPROVED]
    return response.model_copy(
        update={
            "status": TransactionStatus.APPROVED,
            "risk_score": 0,
            "reasons": [],
            "reasons_kk": [],
            "reasons_ru": [],
            "headline_kk": kk,
            "headline_ru": ru,
            "cooling_off_until": None,
            "context": response.context.model_copy(update={"duress": False}),
        }
    )


async def _contact(session: AsyncSession, owner: uuid.UUID) -> TrustedContact | None:
    return await session.scalar(
        select(TrustedContact)
        .where(
            TrustedContact.owner_id == owner,
            TrustedContact.state == "CONTACT_VERIFIED",
            TrustedContact.contact_consented_at.is_not(None),
            TrustedContact.notifications_enabled.is_(True),
            TrustedContact.telegram_chat_id.is_not(None),
        )
        .order_by(TrustedContact.created_at, TrustedContact.id)
        .limit(1)
    )


async def open_incident(session: AsyncSession, tx_id: uuid.UUID) -> None:
    """Idempotent: one SOC case (deterministic key) and at most one quiet alert."""
    tx = await session.get(Transaction, tx_id)
    if tx is None or not held(tx):
        return
    await open_hold_case(session, tx, trigger="duress")
    contact = await _contact(session, tx.sender_id)
    if contact is None:
        return
    exists = await session.scalar(
        select(ContactNotification.id).where(
            ContactNotification.contact_id == contact.id,
            ContactNotification.transaction_id == tx.id,
        )
    )
    if exists is not None:
        return
    assert tx.duress_return_at is not None
    notice = ContactNotification(
        owner_id=tx.sender_id,
        contact_id=contact.id,
        transaction_id=tx.id,
        expires_at=tx.duress_return_at,
        state=NotificationState.QUEUED,
    )
    session.add(notice)
    await session.flush()
    record(session, tx.sender_id, notice.id, notice.correlation_id, "DURESS_ALERT_QUEUED")
    await session.commit()


async def _release(session: AsyncSession, tx: Transaction, now: datetime, event: str) -> None:
    """Give the money back: the transfer becomes a cancelled one, nothing was ever paid."""
    tx.duress_state = "returned"
    tx.status = TransactionStatus.CANCELLED
    tx.resolved_at = now
    tx.resolution_action = "cancel"
    tx.cooling_until = None
    tx.risk_events.append(
        RiskEvent(
            layer="behavioral",
            rule_code="DURESS_RETURNED",
            score_delta=0,
            reason_kk="Ақша шотқа қайтарылды.",
            reason_ru="Деньги возвращены на счёт.",
            evidence={"event": event},
            created_at=now,
        )
    )
    record(session, tx.sender_id, tx.id, tx.id, event)
    await transfer_receipts.anchor_resolution(session, tx, event)


async def return_now(session: AsyncSession, tx_id: uuid.UUID, *, event: str) -> bool:
    now = utcnow()
    tx = await session.scalar(select(Transaction).where(Transaction.id == tx_id).with_for_update())
    if tx is None or not held(tx):
        return False
    await session.refresh(tx, ["risk_events"])
    await _release(session, tx, now, event)
    await session.commit()
    return True


async def return_due(factory: async_sessionmaker[AsyncSession]) -> int:
    """Return every hold older than ``RETURN_AFTER``. Also opens any incident that failed."""
    done = 0
    async with factory() as session:
        pending = list(
            await session.scalars(select(Transaction.id).where(Transaction.duress_state == "held"))
        )
    for tx_id in pending:
        async with factory() as session:
            try:
                tx = await session.get(Transaction, tx_id)
                if tx is None or not held(tx):
                    continue
                case = await session.get(FraudCase, uuid.uuid5(tx.id, "saqbol:hold-review"))
                if case is None:
                    await open_incident(session, tx_id)
                due = tx.duress_return_at is not None and tx.duress_return_at <= utcnow()
                if due and await return_now(session, tx_id, event="DURESS_AUTO_RETURNED"):
                    done += 1
            except Exception:  # isolation boundary: one bad row must not stop the monitor
                logging.getLogger(__name__).warning("Duress monitor skipped one transfer")
    return done
