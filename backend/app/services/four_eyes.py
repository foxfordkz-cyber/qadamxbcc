"""Second-officer approval for high-impact SOC changes; self-approval is refused."""

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.base import utcnow
from app.models.governance import APPROVED, PENDING, REJECTED, SocApproval
from app.services import audit_chain

OFFICER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,55}$")


class ApprovalError(Exception):
    def __init__(self, status: int, code: str) -> None:
        self.status, self.code = status, code
        super().__init__(code)


class ApprovalOut(BaseModel):
    id: uuid.UUID
    kind: str
    subject_id: uuid.UUID
    state: str
    proposed_by: str
    proposed_at: datetime
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None
    payload: dict[str, object]


def out(row: SocApproval) -> ApprovalOut:
    return ApprovalOut(
        id=row.id,
        kind=row.kind,
        subject_id=row.subject_id,
        state=row.state,
        proposed_by=row.proposed_by,
        proposed_at=row.proposed_at,
        decided_by=row.decided_by,
        decided_at=row.decided_at,
        decision_note=row.decision_note,
        payload=dict(row.payload),
    )


def officer(header: str | None) -> str:
    """Identity of the acting officer; the shared service key proves the caller is SOC."""
    if header is None or not OFFICER_RE.fullmatch(header.strip()):
        raise ApprovalError(400, "officer_identity_required")
    return "officer:" + header.strip().lower()


@dataclass(frozen=True)
class Policy:
    enabled: bool
    return_threshold: Decimal

    @classmethod
    def of(cls, settings: Settings) -> "Policy":
        return cls(settings.four_eyes_enabled, settings.return_four_eyes_threshold_kzt)

    def return_needs_second(self, amount: Decimal) -> bool:
        return self.enabled and amount > self.return_threshold


async def pending_for(session: AsyncSession, kind: str, subject: uuid.UUID) -> SocApproval | None:
    return await session.scalar(
        select(SocApproval).where(
            SocApproval.kind == kind,
            SocApproval.subject_id == subject,
            SocApproval.state == PENDING,
        )
    )


async def propose(
    session: AsyncSession,
    kind: str,
    subject: uuid.UUID,
    payload: dict[str, object],
    actor: str,
    *,
    commit: bool = True,
) -> SocApproval:
    existing = await pending_for(session, kind, subject)
    if existing is not None:
        return existing
    row = SocApproval(
        id=uuid.uuid4(),
        kind=kind,
        subject_id=subject,
        payload=payload,
        state=PENDING,
        proposed_by=actor,
        proposed_at=utcnow(),
    )
    session.add(row)
    await audit_chain.append(
        session,
        "soc_approval",
        row.id,
        {"event": "PROPOSED", "kind": kind, "subject_id": str(subject), "actor": actor},
    )
    if commit:
        await session.commit()
    return row


async def claim(
    session: AsyncSession, approval_id: uuid.UUID, state: str, actor: str, note: str | None
) -> SocApproval:
    """Atomically move pending → approved/rejected; the loser of a race gets 409."""
    row = await session.get(SocApproval, approval_id, populate_existing=True)
    if row is None:
        raise ApprovalError(404, "approval_not_found")
    if state == APPROVED and row.proposed_by == actor:
        raise ApprovalError(403, "self_approval_refused")
    moved = await session.execute(
        update(SocApproval)
        .where(SocApproval.id == approval_id, SocApproval.state == PENDING)
        .values(state=state, decided_by=actor, decided_at=utcnow(), decision_note=note)
    )
    if moved.rowcount != 1:  # type: ignore[attr-defined]
        await session.rollback()
        raise ApprovalError(409, "approval_not_pending")
    await session.refresh(row)
    await audit_chain.append(
        session,
        "soc_approval",
        row.id,
        {
            "event": "APPROVED" if state == APPROVED else "REJECTED",
            "kind": row.kind,
            "subject_id": str(row.subject_id),
            "proposed_by": row.proposed_by,
            "actor": actor,
        },
    )
    return row


__all__ = [
    "APPROVED",
    "PENDING",
    "REJECTED",
    "ApprovalError",
    "ApprovalOut",
    "Policy",
    "claim",
    "officer",
    "out",
    "pending_for",
    "propose",
]
