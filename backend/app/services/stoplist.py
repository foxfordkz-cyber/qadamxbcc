"""Shared recipient stop-list: signals, second-officer approval, 72 h hold."""

import hashlib
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.models.governance import (
    VERIFIED_SOURCES,
    SocApproval,
    StoplistEntry,
    StoplistReport,
)
from app.services import audit_chain, four_eyes

WINDOW = timedelta(hours=72)
MIN_CLIENT_REPORTERS = 2
SYSTEM = "system:stoplist"
KIND = "stoplist_add"
CLIENT_SOURCES = ("victim_complaint", "guardian_scam")


def reporter_key(identity: str) -> str:
    return hashlib.sha256(identity.encode()).hexdigest()[:32]


async def active_entry(session: AsyncSession, recipient: uuid.UUID) -> StoplistEntry | None:
    return await session.scalar(
        select(StoplistEntry).where(
            StoplistEntry.recipient_id == recipient,
            StoplistEntry.state == "active",
            StoplistEntry.expires_at > utcnow(),
        )
    )


async def _window(session: AsyncSession, recipient: uuid.UUID) -> list[StoplistReport]:
    return list(
        await session.scalars(
            select(StoplistReport).where(
                StoplistReport.recipient_id == recipient,
                StoplistReport.created_at > utcnow() - WINDOW,
            )
        )
    )


async def reporters(session: AsyncSession, recipient: uuid.UUID) -> int:
    return len({r.reporter_key for r in await _window(session, recipient)})


async def signal(session: AsyncSession, recipient: uuid.UUID, source: str, identity: str) -> None:
    """Record one signal without opening a proposal (no commit)."""
    key = reporter_key(identity)
    existing = await session.scalar(
        select(StoplistReport).where(
            StoplistReport.recipient_id == recipient,
            StoplistReport.source == source,
            StoplistReport.reporter_key == key,
        )
    )
    if existing is not None:
        existing.created_at = utcnow()
    else:
        try:
            async with session.begin_nested():
                session.add(StoplistReport(recipient_id=recipient, source=source, reporter_key=key))
        except IntegrityError:
            pass
        await audit_chain.append(
            session,
            "stoplist",
            recipient,
            {"event": "REPORT_ADDED", "recipient_id": str(recipient), "source": source},
        )
    await session.flush()


async def consider(session: AsyncSession, recipient: uuid.UUID) -> SocApproval | None:
    """Open (or refresh) the single proposal once the evidence is strong enough.

    One unverified client report is never enough: it takes MIN_CLIENT_REPORTERS distinct
    clients, or a verified source (SOC hub mark, registry hit, officer judgement).
    """
    if await active_entry(session, recipient):
        return None
    rows = await _window(session, recipient)
    clients = len({r.reporter_key for r in rows if r.source in CLIENT_SOURCES})
    verified = any(r.source in VERIFIED_SOURCES for r in rows)
    if clients < MIN_CLIENT_REPORTERS and not verified:
        return None
    payload: dict[str, object] = {
        "clients": clients,
        "sources": sorted({r.source for r in rows}),
        # Officers whose own judgement is part of the evidence may not approve it.
        "officer_keys": sorted({r.reporter_key for r in rows if r.source == "soc_officer"}),
    }
    pending = await four_eyes.pending_for(session, KIND, recipient)
    if pending is not None:
        pending.payload = {**pending.payload, **payload}
        return pending
    return await four_eyes.propose(session, KIND, recipient, payload, SYSTEM, commit=False)


async def feed(
    session: AsyncSession, recipient: uuid.UUID, source: str, identity: str
) -> SocApproval | None:
    await signal(session, recipient, source, identity)
    return await consider(session, recipient)


def barred(approval: SocApproval, actor: str) -> bool:
    keys = approval.payload.get("officer_keys", [])
    return isinstance(keys, list) and reporter_key(actor) in keys


async def clients_for(session: AsyncSession, recipient: uuid.UUID) -> int:
    """Number of reporters behind an active entry; 0 when the recipient is not stop-listed."""
    if await active_entry(session, recipient) is None:
        return 0
    return max(1, await reporters(session, recipient))


async def activate(session: AsyncSession, approval: SocApproval, actor: str) -> StoplistEntry:
    now = utcnow()
    await session.execute(
        update(StoplistEntry)
        .where(StoplistEntry.recipient_id == approval.subject_id, StoplistEntry.state == "active")
        .values(state="expired", closed_at=now, closed_by="system:expiry")
    )
    entry = StoplistEntry(
        id=uuid.uuid4(),
        recipient_id=approval.subject_id,
        state="active",
        approval_id=approval.id,
        created_at=now,
        expires_at=now + WINDOW,
    )
    session.add(entry)
    await audit_chain.append(
        session,
        "stoplist",
        entry.id,
        {
            "event": "ENTRY_ACTIVATED",
            "recipient_id": str(entry.recipient_id),
            "approval_id": str(approval.id),
            "proposed_by": approval.proposed_by,
            "approved_by": actor,
            "expires_at": entry.expires_at.isoformat(),
        },
    )
    return entry


async def renew(session: AsyncSession, recipient: uuid.UUID, actor: str) -> StoplistEntry:
    entry = await active_entry(session, recipient)
    if entry is None:
        raise four_eyes.ApprovalError(409, "stoplist_entry_not_active")
    entry.expires_at = utcnow() + WINDOW
    entry.renewals += 1
    await audit_chain.append(
        session,
        "stoplist",
        entry.id,
        {
            "event": "ENTRY_RENEWED",
            "recipient_id": str(recipient),
            "actor": actor,
            "expires_at": entry.expires_at.isoformat(),
            "renewals": entry.renewals,
        },
    )
    await session.commit()
    return entry


async def remove(
    session: AsyncSession, recipient: uuid.UUID, actor: str, note: str
) -> StoplistEntry:
    entry = await active_entry(session, recipient)
    if entry is None:
        raise four_eyes.ApprovalError(409, "stoplist_entry_not_active")
    entry.state, entry.closed_by, entry.closed_at = "removed", actor, utcnow()
    await audit_chain.append(
        session,
        "stoplist",
        entry.id,
        {"event": "ENTRY_REMOVED", "recipient_id": str(recipient), "actor": actor, "note": note},
    )
    await session.commit()
    return entry


async def expire_due(session: AsyncSession) -> int:
    due = list(
        await session.scalars(
            select(StoplistEntry).where(
                StoplistEntry.state == "active", StoplistEntry.expires_at <= utcnow()
            )
        )
    )
    for entry in due:
        entry.state, entry.closed_by, entry.closed_at = "expired", "system:expiry", utcnow()
        await audit_chain.append(
            session,
            "stoplist",
            entry.id,
            {"event": "ENTRY_EXPIRED", "recipient_id": str(entry.recipient_id)},
        )
    if due:
        await session.commit()
    return len(due)


async def count_active(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(StoplistEntry)
            .where(StoplistEntry.state == "active", StoplistEntry.expires_at > utcnow())
        )
        or 0
    )


def expires_in(entry: StoplistEntry, now: datetime | None = None) -> int:
    return max(0, int((entry.expires_at - (now or utcnow())).total_seconds()))
