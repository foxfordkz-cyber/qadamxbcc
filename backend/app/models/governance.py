"""Four-eyes approvals and the hash-chained audit ledger."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow

PENDING = "pending_approval"
APPROVED = "approved"
REJECTED = "rejected"


class SocApproval(Base):
    """A SOC change that takes effect only after a second, different officer approves it."""

    __tablename__ = "soc_approvals"
    __table_args__ = (
        CheckConstraint("state IN ('pending_approval', 'approved', 'rejected')", name="state"),
        CheckConstraint("kind IN ('lift_flag', 'return_clear')", name="kind"),
        Index(
            "uq_soc_approvals_pending_subject",
            "kind",
            "subject_id",
            unique=True,
            postgresql_where=text("state = 'pending_approval'"),
            sqlite_where=text("state = 'pending_approval'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(24))
    subject_id: Mapped[uuid.UUID] = mapped_column(index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(20), default=PENDING)
    proposed_by: Mapped[str] = mapped_column(String(64))
    proposed_at: Mapped[datetime] = mapped_column(default=utcnow)
    decided_by: Mapped[str | None] = mapped_column(String(64))
    decided_at: Mapped[datetime | None] = mapped_column()
    decision_note: Mapped[str | None] = mapped_column(String(200))


class AuditChain(Base):
    """Append-only: hash = SHA-256(prev_hash + canonical JSON of record)."""

    __tablename__ = "audit_chain"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    record: Mapped[dict[str, Any]] = mapped_column(JSON)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class AuditChainHead(Base):
    """Single row; locking it serializes appends so the chain never forks."""

    __tablename__ = "audit_chain_head"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    last_seq: Mapped[int] = mapped_column(Integer, default=0)
    last_hash: Mapped[str] = mapped_column(String(64))
