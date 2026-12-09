"""Operation-bound reviews in the synthetic wallet. Financial decisions stay in TransferService."""

import asyncio
import logging
import uuid
from datetime import timedelta

from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from app.db.base import utcnow
from app.integrations.cases.hold_case import SYSTEM, Trigger, open_hold_case
from app.integrations.cases.models import FraudCase
from app.integrations.models import ContactNotification, GuardianReport, TrustedContact
from app.integrations.telegram.schemas import NotificationState
from app.models import RiskEvent, Transaction, TransactionStatus
from app.models.family_approval import FamilyApproval
from app.services.antifraud import AntifraudEngine
from app.services.duress import return_due
from app.services.transfers import TransferService

__all__ = [
    "SYSTEM",
    "escalate_due",
    "escalate_unavailable",
    "monitor",
    "recheck_postponed",
    "review",
]


async def review(db: AsyncSession, tx: Transaction, *, trigger: Trigger) -> uuid.UUID:
    return await open_hold_case(db, tx, trigger=trigger)


async def escalate_due(factory: async_sessionmaker[AsyncSession]) -> None:
    now = utcnow()
    deadline = func.coalesce(FamilyApproval.expires_at, ContactNotification.expires_at)
    unanswered = ContactNotification.state.in_(
        [
            NotificationState.QUEUED,
            NotificationState.SENT,
            NotificationState.FAILED,
            NotificationState.EXPIRED,
        ]
    ) | (
        FamilyApproval.transaction_id.is_not(None)
        & (ContactNotification.state == NotificationState.ACKNOWLEDGED)
    )
    # Stage guardians only ever escalate by answering «suspicion»; silence from them proves nothing.
    jury = ContactNotification.contact_id.in_(
        select(TrustedContact.id).where(TrustedContact.is_jury.is_(True))
    )
    due = (
        select(Transaction.id, ContactNotification.state)
        .join(ContactNotification, ContactNotification.transaction_id == Transaction.id)
        .outerjoin(FamilyApproval, FamilyApproval.transaction_id == Transaction.id)
        .where(
            Transaction.status == TransactionStatus.COOLING_OFF,
            ContactNotification.owner_id == Transaction.sender_id,
            or_(
                FamilyApproval.transaction_id.is_(None),
                FamilyApproval.contact_id == ContactNotification.contact_id,
                jury,
            ),
            deadline > now - timedelta(days=7),
            or_(
                ContactNotification.state == NotificationState.SUSPICION,
                (deadline <= now) & unanswered & FamilyApproval.approved_at.is_(None) & ~jury,
            ),
            ~exists(
                select(GuardianReport.id)
                .join(FraudCase, FraudCase.report_id == GuardianReport.id)
                .where(
                    GuardianReport.transaction_id == Transaction.id,
                    FraudCase.id == GuardianReport.id,
                )
            ),
        )
        .order_by(deadline, Transaction.id)
    )
    async with factory() as db:
        ids = [row[0] for row in (await db.execute(due.limit(32))).all()]
    for key in ids:
        async with factory() as db:
            tx = await db.scalar(select(Transaction).where(Transaction.id == key).with_for_update())
            state = (await db.execute(due.where(Transaction.id == key).limit(1))).first()
            if tx and state:
                await review(
                    db,
                    tx,
                    trigger="suspicion" if state[1] == NotificationState.SUSPICION else "deadline",
                )


async def escalate_unavailable(factory: async_sessionmaker[AsyncSession]) -> None:
    """Safety net: a held transfer whose second confirmation was never deliverable
    still gets exactly one SOC case (the case key is derived from the transaction)."""
    due = (
        select(Transaction.id)
        .join(FamilyApproval, FamilyApproval.transaction_id == Transaction.id)
        .where(
            Transaction.status == TransactionStatus.COOLING_OFF,
            FamilyApproval.approved_at.is_(None),
            ~exists(
                select(ContactNotification.id).where(
                    ContactNotification.transaction_id == Transaction.id,
                    ~ContactNotification.contact_id.in_(
                        select(TrustedContact.id).where(TrustedContact.is_jury.is_(True))
                    ),
                )
            ),
            ~exists(
                select(GuardianReport.id)
                .join(FraudCase, FraudCase.report_id == GuardianReport.id)
                .where(
                    GuardianReport.transaction_id == Transaction.id,
                    FraudCase.id == GuardianReport.id,
                )
            ),
        )
        .order_by(Transaction.id)
    )
    async with factory() as db:
        ids = [row[0] for row in (await db.execute(due.limit(32))).all()]
    for key in ids:
        async with factory() as db:
            tx = await db.scalar(select(Transaction).where(Transaction.id == key).with_for_update())
            if tx and tx.status == TransactionStatus.COOLING_OFF:
                await review(db, tx, trigger="approval_unavailable")


async def recheck_postponed(
    factory: async_sessionmaker[AsyncSession], engine: AntifraudEngine
) -> None:
    """Re-score holds whose postponed hour has passed. It never releases money."""
    outcome = aliased(RiskEvent)
    due = (
        select(Transaction.id)
        .join(RiskEvent, RiskEvent.transaction_id == Transaction.id)
        .where(
            Transaction.status == TransactionStatus.COOLING_OFF,
            Transaction.cooling_until <= utcnow(),
            RiskEvent.rule_code == "CUSTOMER_POSTPONED",
            ~exists(
                select(outcome.id).where(
                    outcome.transaction_id == Transaction.id,
                    outcome.rule_code.in_(["POSTPONE_ESCALATED", "POSTPONE_CLEARED"]),
                )
            ),
        )
        .order_by(Transaction.cooling_until, Transaction.id)
    )
    async with factory() as db:
        ids = list(await db.scalars(due.limit(32)))
    for key in ids:
        async with factory() as db:
            try:
                await TransferService(db, engine).recheck_postponed(key)
            except Exception:  # isolation boundary: one bad row must not stop the monitor
                logging.getLogger(__name__).warning("Postponed re-check skipped one transfer")


async def monitor(factory: async_sessionmaker[AsyncSession], engine: AntifraudEngine) -> None:
    while True:
        try:
            await escalate_due(factory)
            await escalate_unavailable(factory)
            await return_due(factory)
            await recheck_postponed(factory, engine)
        except SQLAlchemyError:
            logging.getLogger(__name__).warning("Guardian deadline check unavailable")
        await asyncio.sleep(15)
