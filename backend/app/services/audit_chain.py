"""Tamper-evident audit ledger: every record commits to the one before it."""

import hashlib
import json
import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.integrations.models import IntegrationAudit
from app.models.governance import AuditChain, AuditChainHead

GENESIS = "0" * 64
PAGE = 500


class ChainVerdict(BaseModel):
    ok: bool
    checked: int
    first_broken_id: int | None = None


def canonical(record: dict[str, Any]) -> str:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def link(prev_hash: str, record: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + canonical(record)).encode()).hexdigest()


def append_sync(
    session: Session, source: str, ref_id: uuid.UUID | None, data: dict[str, Any]
) -> str:
    """Append under the head-row lock; safe inside a flush, runs in the caller's transaction.

    Returns the new record's hash, which callers may keep as a reference to it.
    """
    head = next((o for o in session.new if isinstance(o, AuditChainHead)), None)
    if head is None:
        head = session.scalar(
            select(AuditChainHead).where(AuditChainHead.id == 1).with_for_update()
        )
    if head is None:
        head = AuditChainHead(id=1, last_seq=0, last_hash=GENESIS)
        session.add(head)
    record = {
        "source": source,
        "ref_id": str(ref_id) if ref_id else None,
        "at": utcnow().isoformat(),
        "data": json.loads(json.dumps(data, default=str)),
    }
    digest = link(head.last_hash, record)
    session.add(AuditChain(record=record, prev_hash=head.last_hash, hash=digest))
    head.last_seq, head.last_hash = head.last_seq + 1, digest
    return digest


async def append(
    session: AsyncSession, source: str, ref_id: uuid.UUID | None, data: dict[str, Any]
) -> str:
    return await session.run_sync(lambda sync: append_sync(sync, source, ref_id, data))


@event.listens_for(Session, "before_flush")
def _chain_integration_audit(session: Session, *_: object) -> None:
    fresh = [obj for obj in session.new if isinstance(obj, IntegrationAudit)]
    for audit in fresh:
        audit.id = audit.id or uuid.uuid4()
        append_sync(
            session,
            "integration_audit",
            audit.id,
            {
                "event": audit.event,
                "owner_id": str(audit.owner_id),
                "resource_id": str(audit.resource_id),
                "correlation_id": str(audit.correlation_id),
            },
        )


async def verify(session: AsyncSession) -> ChainVerdict:
    prev, checked, last_seq = GENESIS, 0, 0
    cursor = 0
    while True:
        rows = list(
            await session.scalars(
                select(AuditChain)
                .where(AuditChain.seq > cursor)
                .order_by(AuditChain.seq)
                .limit(PAGE)
            )
        )
        if not rows:
            break
        for row in rows:
            if row.prev_hash != prev or row.hash != link(prev, row.record):
                return ChainVerdict(ok=False, checked=checked, first_broken_id=row.seq)
            prev, checked, last_seq = row.hash, checked + 1, row.seq
        cursor = rows[-1].seq
    head = await session.get(AuditChainHead, 1, populate_existing=True)
    if (head.last_hash if head else GENESIS) != prev:
        return ChainVerdict(ok=False, checked=checked, first_broken_id=last_seq + 1)
    return ChainVerdict(ok=True, checked=checked)


async def intact_through(session: AsyncSession, seq: int) -> bool:
    """True when every record from the genesis up to and including ``seq`` links correctly.

    A receipt check needs only its own prefix: records appended later cannot change it.
    """
    prev, cursor = GENESIS, 0
    while cursor < seq:
        rows = list(
            await session.scalars(
                select(AuditChain)
                .where(AuditChain.seq > cursor, AuditChain.seq <= seq)
                .order_by(AuditChain.seq)
                .limit(PAGE)
            )
        )
        if not rows:
            return False
        for row in rows:
            if row.prev_hash != prev or row.hash != link(prev, row.record):
                return False
            prev = row.hash
        cursor = rows[-1].seq
    return True
