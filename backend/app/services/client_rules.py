"""Client rules and the credit lock.

Tightening a protection takes effect at once. Relaxing it takes effect after ``RELAX_DELAY``:
a fraudster who holds the phone for a few minutes cannot switch the protection off and use it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.models.client_rules import ClientRules, SyntheticLoan

RELAX_DELAY: Final = timedelta(hours=24)
LOAN_WINDOW: Final = timedelta(hours=24)
MAX_LOAN_KZT: Final = Decimal("100000000")
LOAN_KINDS: Final = ("consumer_loan", "limit_increase")
_UNSET: Final = object()


class CreditLockedError(Exception):
    """The client turned the credit lock on; new loans are refused."""


@dataclass(frozen=True, slots=True)
class RuleView:
    max_new_recipient_kzt: Decimal | None
    night_transfers_off: bool
    credit_lock: bool
    credit_lock_off_at: datetime | None
    pending: dict[str, dict[str, Any]]


def _aware(value: datetime) -> datetime:
    from datetime import UTC

    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _materialize(row: ClientRules, now: datetime) -> None:
    """Apply relaxations whose delay is over. The caller commits."""
    pending = dict(row.pending or {})
    for field, change in list(pending.items()):
        if _aware(datetime.fromisoformat(change["at"])) > now:
            continue
        value = change["value"]
        if field == "max_new_recipient_kzt":
            row.max_new_recipient_kzt = None if value is None else Decimal(value)
        elif field == "night_transfers_off":
            row.night_transfers_off = bool(value)
        del pending[field]
    row.pending = pending
    if row.credit_lock and row.credit_lock_off_at and _aware(row.credit_lock_off_at) <= now:
        row.credit_lock = False
        row.credit_lock_off_at = None


def _view(row: ClientRules | None, now: datetime) -> RuleView:
    if row is None:
        return RuleView(None, False, False, None, {})
    # Read-only projection: do not mutate the ORM row on a GET.
    max_amount = row.max_new_recipient_kzt
    night = row.night_transfers_off
    lock = row.credit_lock
    lock_off = row.credit_lock_off_at
    pending: dict[str, dict[str, Any]] = {}
    for field, change in (row.pending or {}).items():
        if _aware(datetime.fromisoformat(change["at"])) <= now:
            if field == "max_new_recipient_kzt":
                max_amount = None if change["value"] is None else Decimal(change["value"])
            elif field == "night_transfers_off":
                night = bool(change["value"])
        else:
            pending[field] = change
    if lock and lock_off and _aware(lock_off) <= now:
        lock, lock_off = False, None
    return RuleView(max_amount, night, lock, lock_off, pending)


async def _row(
    session: AsyncSession, owner: uuid.UUID, *, lock: bool = False
) -> ClientRules | None:
    stmt = select(ClientRules).where(ClientRules.owner_id == owner)
    return await session.scalar(stmt.with_for_update() if lock else stmt)


async def current(session: AsyncSession, owner: uuid.UUID, now: datetime | None = None) -> RuleView:
    return _view(await _row(session, owner), now or utcnow())


def _stricter_max(new: Decimal | None, old: Decimal | None) -> bool:
    if old is None:
        return new is not None
    return new is not None and new < old


async def set_rules(
    session: AsyncSession,
    owner: uuid.UUID,
    *,
    max_new_recipient_kzt: Decimal | object | None = _UNSET,
    night_transfers_off: bool | object = _UNSET,
    now: datetime | None = None,
) -> RuleView:
    """Apply a partial update. Stricter values land now; looser ones wait ``RELAX_DELAY``."""
    now = now or utcnow()
    row = await _row(session, owner, lock=True)
    if row is None:
        row = ClientRules(owner_id=owner, pending={})
        session.add(row)
    _materialize(row, now)
    pending = dict(row.pending or {})
    at = (now + RELAX_DELAY).isoformat()
    if max_new_recipient_kzt is not _UNSET:
        target = max_new_recipient_kzt
        assert target is None or isinstance(target, Decimal)
        if target == row.max_new_recipient_kzt:
            pending.pop("max_new_recipient_kzt", None)
        elif _stricter_max(target, row.max_new_recipient_kzt):
            row.max_new_recipient_kzt = target
            pending.pop("max_new_recipient_kzt", None)
        else:
            pending["max_new_recipient_kzt"] = {
                "value": None if target is None else str(target),
                "at": at,
            }
    if night_transfers_off is not _UNSET:
        want = bool(night_transfers_off)
        if want == row.night_transfers_off:
            pending.pop("night_transfers_off", None)
        elif want:
            row.night_transfers_off = True
            pending.pop("night_transfers_off", None)
        else:
            pending["night_transfers_off"] = {"value": False, "at": at}
    row.pending = pending
    await session.flush()
    return _view(row, now)


async def set_credit_lock(
    session: AsyncSession, owner: uuid.UUID, *, enabled: bool, now: datetime | None = None
) -> RuleView:
    now = now or utcnow()
    row = await _row(session, owner, lock=True)
    if row is None:
        row = ClientRules(owner_id=owner, pending={})
        session.add(row)
    _materialize(row, now)
    if enabled:
        row.credit_lock = True
        row.credit_lock_off_at = None
    elif row.credit_lock and row.credit_lock_off_at is None:
        row.credit_lock_off_at = now + RELAX_DELAY
    await session.flush()
    return _view(row, now)


async def open_loan(
    session: AsyncSession,
    owner: uuid.UUID,
    *,
    kind: str,
    amount_kzt: Decimal,
    now: datetime | None = None,
) -> SyntheticLoan:
    now = now or utcnow()
    row = await _row(session, owner, lock=True)
    if _view(row, now).credit_lock:
        raise CreditLockedError
    loan = SyntheticLoan(owner_id=owner, kind=kind, amount_kzt=amount_kzt, created_at=now)
    session.add(loan)
    await session.flush()
    return loan


async def recent_loan_total(session: AsyncSession, owner: uuid.UUID, at: datetime) -> Decimal:
    """Credit taken in the 24 hours up to ``at``."""
    total = await session.scalar(
        select(func.coalesce(func.sum(SyntheticLoan.amount_kzt), 0)).where(
            SyntheticLoan.owner_id == owner,
            SyntheticLoan.created_at > at - LOAN_WINDOW,
            SyntheticLoan.created_at <= at,
        )
    )
    return Decimal(total or 0)


async def loans(session: AsyncSession, owner: uuid.UUID) -> list[SyntheticLoan]:
    rows = await session.scalars(
        select(SyntheticLoan)
        .where(SyntheticLoan.owner_id == owner)
        .order_by(SyntheticLoan.created_at.desc(), SyntheticLoan.id)
        .limit(50)
    )
    return list(rows)
