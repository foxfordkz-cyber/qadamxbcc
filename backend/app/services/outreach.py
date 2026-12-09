"""Warn everyone who paid a blocked mule hub.

When SOC marks a hub, find every client who paid the hub, or a collector drop linked to it,
in the last 72 hours. Each client gets one callback task in the SOC queue, an in-app warning
and, if a trusted contact consented to alerts, one Telegram message to that contact.
Running it again for the same hub never duplicates a task or resends a message.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.models import TrustedContact
from app.models import Account, Transaction, TransactionStatus
from app.models.outreach import OutreachNotice, OutreachTask

WINDOW: Final = timedelta(hours=72)
CALL_CENTER: Final = "505"
# A drop collects from several people. One ordinary payer of the hub is not a drop.
MIN_DROP_SENDERS: Final = 2
# Rate limits: tasks created per run, Telegram messages per minute (enforced by the worker).
MAX_CLIENTS_PER_RUN: Final = 200
MAX_TELEGRAM_PER_MINUTE: Final = 20
OUTCOMES: Final = ("reached", "no_answer", "not_victim", "declined", "money_returned")
# "No answer" is a retry: a later call may still record what happened.
RETRYABLE: Final = "no_answer"

CLIENT_WARNING: Final[dict[str, str]] = {
    "kk": (
        "Сіз соңғы 72 сағатта алаяқтықпен байланысты алушыға ақша аудардыңыз. "
        "Егер сізден төлем жасауды біреу сұраса, бізге қоңырау шалыңыз: 505."
    ),
    "ru": (
        "За последние 72 часа вы переводили деньги получателю, связанному с мошенничеством. "
        "Если вас кто-то просил заплатить, позвоните нам: 505."
    ),
}
CONTACT_WARNING: Final[dict[str, str]] = {
    "kk": (
        "Saq Bol · Ескерту\nЖақыныңыз жуырда алаяқтықпен байланысты алушыға ақша аударды. "
        "Егер оған төлем жасауды біреу сұраса, онымен байланысыңыз "
        "және 505 нөміріне қоңырау шалыңыз."
    ),
    "ru": (
        "Saq Bol · Предупреждение\nВаш близкий недавно перевёл деньги получателю, "
        "связанному с мошенничеством. Если его просили заплатить, свяжитесь с ним "
        "и позвоните по номеру 505."
    ),
}


class OutreachError(Exception):
    def __init__(self, status: int, code: str) -> None:
        self.status, self.code = status, code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class Victim:
    client_id: uuid.UUID
    via: str
    drop_id: uuid.UUID | None
    payments: int
    total: Decimal
    last_paid_at: datetime


def priority(total: Decimal, last_paid_at: datetime, now: datetime) -> int:
    """0..100: up to 60 for the amount (300 000 ₸ and above), up to 40 for how recent it is."""
    amount_pts = min(60, int(total / Decimal("5000")))
    age = max(0.0, (now - _aware(last_paid_at)).total_seconds())
    recency_pts = max(0, round(40 * (1 - age / WINDOW.total_seconds())))
    return int(amount_pts + recency_pts)


def _aware(value: datetime) -> datetime:
    from datetime import UTC

    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _settled(since: datetime, now: datetime) -> ColumnElement[bool]:
    paid = func.coalesce(Transaction.resolved_at, Transaction.created_at)
    return and_(
        Transaction.status == TransactionStatus.APPROVED,
        Transaction.currency == "KZT",
        Transaction.sender_id != Transaction.recipient_id,
        paid >= since,
        paid <= now,
    )


async def drops_of(session: AsyncSession, hub_id: uuid.UUID, now: datetime) -> set[uuid.UUID]:
    """Collectors tied to the hub: paid it, or got paid by it, and several people paid them."""
    since = now - WINDOW
    ok = _settled(since, now)
    linked: set[uuid.UUID] = set(
        await session.scalars(
            select(Transaction.sender_id).where(ok, Transaction.recipient_id == hub_id)
        )
    )
    linked |= set(
        await session.scalars(
            select(Transaction.recipient_id).where(ok, Transaction.sender_id == hub_id)
        )
    )
    linked.discard(hub_id)
    if not linked:
        return set()
    rows = await session.execute(
        select(Transaction.recipient_id)
        .where(ok, Transaction.recipient_id.in_(linked), Transaction.sender_id != hub_id)
        .group_by(Transaction.recipient_id)
        .having(func.count(func.distinct(Transaction.sender_id)) >= MIN_DROP_SENDERS)
    )
    return {row[0] for row in rows}


async def victims_of(session: AsyncSession, hub_id: uuid.UUID, now: datetime) -> list[Victim]:
    drops = await drops_of(session, hub_id, now)
    targets = drops | {hub_id}
    rows = await session.execute(
        select(
            Transaction.sender_id,
            Transaction.recipient_id,
            Transaction.amount,
            func.coalesce(Transaction.resolved_at, Transaction.created_at),
        )
        .where(
            _settled(now - WINDOW, now),
            Transaction.recipient_id.in_(targets),
            Transaction.sender_id.not_in(targets),
        )
        .limit(5000)
    )
    grouped: dict[uuid.UUID, list[tuple[uuid.UUID, Decimal, datetime]]] = {}
    for sender, recipient, amount, paid in rows:
        grouped.setdefault(sender, []).append((recipient, Decimal(amount), _aware(paid)))
    found: list[Victim] = []
    for client, items in grouped.items():
        direct = any(recipient == hub_id for recipient, _, _ in items)
        latest = max(items, key=lambda item: item[2])
        found.append(
            Victim(
                client_id=client,
                via="hub" if direct else "drop",
                drop_id=None if direct else latest[0],
                payments=len(items),
                total=sum((amount for _, amount, _ in items), Decimal(0)),
                last_paid_at=latest[2],
            )
        )
    found.sort(key=lambda v: (-priority(v.total, v.last_paid_at, now), str(v.client_id)))
    return found


async def contacts_for(session: AsyncSession, client_id: uuid.UUID) -> list[TrustedContact]:
    """Only verified contacts who consented, with alerts on. Anyone else is an opt-out."""
    rows = await session.scalars(
        select(TrustedContact)
        .where(
            TrustedContact.owner_id == client_id,
            TrustedContact.state == "CONTACT_VERIFIED",
            TrustedContact.contact_consented_at.is_not(None),
            TrustedContact.notifications_enabled.is_(True),
            TrustedContact.telegram_chat_id.is_not(None),
        )
        .order_by(TrustedContact.created_at, TrustedContact.id)
    )
    return list(rows)


async def run_for_hub(
    session: AsyncSession, hub_id: uuid.UUID, *, now: datetime | None = None
) -> dict[str, int]:
    """Create the callback tasks and queue the warnings. Safe to repeat."""
    now = now or utcnow()
    hub = await session.get(Account, hub_id)
    if hub is None:
        raise OutreachError(404, "account_not_found")
    if not hub.is_flagged:
        raise OutreachError(409, "hub_not_flagged")
    found = await victims_of(session, hub_id, now)
    capped = max(0, len(found) - MAX_CLIENTS_PER_RUN)
    created = existing = queued = no_contact = 0
    for victim in found[:MAX_CLIENTS_PER_RUN]:
        score = priority(victim.total, victim.last_paid_at, now)
        task = await session.scalar(
            select(OutreachTask).where(
                OutreachTask.hub_id == hub_id, OutreachTask.client_id == victim.client_id
            )
        )
        if task is not None:
            existing += 1
            if task.state == "open":
                task.payments = victim.payments
                task.total_kzt = victim.total
                task.last_paid_at = victim.last_paid_at
                task.priority = score
            continue
        task = OutreachTask(
            hub_id=hub_id,
            client_id=victim.client_id,
            via=victim.via,
            drop_id=victim.drop_id,
            payments=victim.payments,
            total_kzt=victim.total,
            last_paid_at=victim.last_paid_at,
            priority=score,
            created_at=now,
        )
        session.add(task)
        await session.flush()
        created += 1
        record(session, victim.client_id, task.id, task.id, "HUB_OUTREACH_TASK_CREATED")
        contacts = await contacts_for(session, victim.client_id)
        if not contacts:
            no_contact += 1
        for contact in contacts:
            session.add(OutreachNotice(task_id=task.id, contact_id=contact.id, created_at=now))
            queued += 1
    await session.commit()
    return {
        "found": len(found),
        "created": created,
        "existing": existing,
        "telegram_queued": queued,
        "without_trusted_contact": no_contact,
        "not_processed": capped,
    }


def mask_name(full_name: str) -> str:
    """First name and the initial of the surname: enough for a call, not a full identity."""
    parts = full_name.split()
    if len(parts) < 2:
        return parts[0][:1] + "***" if parts else "***"
    return f"{parts[0]} {parts[1][0]}."


async def masked_names(session: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = await session.execute(select(Account.id, Account.full_name).where(Account.id.in_(ids)))
    return {row[0]: mask_name(row[1]) for row in rows}


async def preview(
    session: AsyncSession, hub_id: uuid.UUID, *, now: datetime | None = None
) -> dict[str, object]:
    """Who the button would warn, without creating anything. Names are masked."""
    now = now or utcnow()
    hub = await session.get(Account, hub_id)
    if hub is None:
        raise OutreachError(404, "account_not_found")
    if not hub.is_flagged:
        raise OutreachError(409, "hub_not_flagged")
    found = await victims_of(session, hub_id, now)
    shown = found[:MAX_CLIENTS_PER_RUN]
    names = await masked_names(
        session, {v.client_id for v in shown} | {v.drop_id for v in shown if v.drop_id}
    )
    with_contact = 0
    items: list[dict[str, object]] = []
    for victim in shown:
        contact = bool(await contacts_for(session, victim.client_id))
        with_contact += contact
        items.append(
            {
                "client_id": victim.client_id,
                "client": names.get(victim.client_id, "***"),
                "via": victim.via,
                "drop": names.get(victim.drop_id) if victim.drop_id else None,
                "payments": victim.payments,
                "amount_kzt": format(victim.total.quantize(Decimal("0.01")), "f"),
                "last_paid_at": victim.last_paid_at,
                "priority": priority(victim.total, victim.last_paid_at, now),
                "trusted_contact": contact,
            }
        )
    return {
        "hub_id": hub_id,
        "found": len(found),
        "with_trusted_contact": with_contact,
        "not_processed": max(0, len(found) - MAX_CLIENTS_PER_RUN),
        "items": items,
    }


async def queue(
    session: AsyncSession, *, state: str = "open", hub_id: uuid.UUID | None = None, limit: int = 50
) -> list[OutreachTask]:
    stmt = select(OutreachTask).where(OutreachTask.state == state)
    if hub_id is not None:
        stmt = stmt.where(OutreachTask.hub_id == hub_id)
    rows = await session.scalars(
        stmt.order_by(
            OutreachTask.priority.desc(), OutreachTask.last_paid_at.desc(), OutreachTask.id
        ).limit(limit)
    )
    return list(rows)


async def close_task(
    session: AsyncSession, task_id: uuid.UUID, *, outcome: str, officer: str
) -> OutreachTask:
    if outcome not in OUTCOMES:
        raise OutreachError(422, "invalid_outcome")
    task = await session.scalar(
        select(OutreachTask).where(OutreachTask.id == task_id).with_for_update()
    )
    if task is None:
        raise OutreachError(404, "task_not_found")
    if task.state == "done" and (task.outcome != RETRYABLE or outcome == RETRYABLE):
        return task
    task.state = "done"
    task.outcome = outcome
    task.closed_by = officer
    task.closed_at = utcnow()
    record(session, task.client_id, task.id, task.id, "HUB_OUTREACH_TASK_CLOSED")
    await session.commit()
    return task


async def warnings_for(session: AsyncSession, client_id: uuid.UUID) -> list[dict[str, object]]:
    rows = await session.scalars(
        select(OutreachTask)
        .where(OutreachTask.client_id == client_id)
        .order_by(OutreachTask.created_at.desc(), OutreachTask.id)
        .limit(20)
    )
    return [
        {
            "id": task.id,
            "created_at": task.created_at,
            "amount_kzt": format(task.total_kzt.quantize(Decimal("0.01")), "f"),
            "last_paid_at": task.last_paid_at,
            "call": CALL_CENTER,
            "text_kk": CLIENT_WARNING["kk"],
            "text_ru": CLIENT_WARNING["ru"],
        }
        for task in rows
    ]
