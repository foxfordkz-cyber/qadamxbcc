"""Operation-bound reviews in the synthetic wallet. Financial decisions stay in TransferService."""

import asyncio
import logging
import uuid
from datetime import timedelta

from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.integrations.cases.hold_case import SYSTEM, Trigger, open_hold_case
from app.integrations.cases.models import FraudCase
from app.integrations.models import ContactNotification, GuardianReport
from app.integrations.telegram.family import finalize_removals
from app.integrations.telegram.schemas import NotificationState
from app.models import Transaction, TransactionStatus
from app.models.family_approval import FamilyApproval
from app.services.duress import return_due

__all__ = ["SYSTEM", "escalate_due", "escalate_unavailable", "monitor", "review"]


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
            ),
            deadline > now - timedelta(days=7),
            or_(
                ContactNotification.state == NotificationState.SUSPICION,
                (deadline <= now) & unanswered & FamilyApproval.approved_at.is_(None),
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
                    ContactNotification.transaction_id == Transaction.id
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


async def monitor(factory: async_sessionmaker[AsyncSession]) -> None:
    while True:
        try:
            await escalate_due(factory)
            await escalate_unavailable(factory)
            await return_due(factory)
            async with factory() as db:
                await finalize_removals(db)
        except SQLAlchemyError:
            logging.getLogger(__name__).warning("Guardian deadline check unavailable")
        await asyncio.sleep(15)
