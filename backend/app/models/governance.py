"""Four-eyes approvals and the hash-chained audit ledger."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Index, Integer, String, UniqueConstraint, text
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
        CheckConstraint("kind IN ('lift_flag', 'return_clear', 'stoplist_add')", name="kind"),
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


class TransferReceipt(Base):
    """Public reference to a protective transfer decision anchored in ``audit_chain``.

    ``code`` is the unguessable public identifier printed on the client's receipt. The
    chain records are the source of truth; this row only points at them by hash and keeps
    the bank's last signature over the receipt statement.
    """

    __tablename__ = "transfer_receipts"

    transaction_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    decision_hash: Mapped[str] = mapped_column(String(64))
    resolution_hash: Mapped[str | None] = mapped_column(String(64))
    signed_hash: Mapped[str | None] = mapped_column(String(64))
    public_key: Mapped[str | None] = mapped_column(String(64))
    signature: Mapped[str | None] = mapped_column(String(128))


STOPLIST_SOURCES = (
    "victim_complaint",
    "guardian_scam",
    "soc_hub",
    "lookalike_registry",
    "soc_officer",
)
# A payee caught by the remote-control decoy is a machine-verified signal: it opens a
# proposal at once, and a second officer still has to approve it.
VERIFIED_SOURCES = frozenset({"soc_hub", "lookalike_registry", "soc_officer", "remote_decoy"})


class StoplistReport(Base):
    """One independent signal about a recipient; the reporter is stored only as a hash."""

    __tablename__ = "stoplist_reports"
    __table_args__ = (
        UniqueConstraint("recipient_id", "source", "reporter_key", name="uq_stoplist_report"),
        CheckConstraint(
            "source IN ('victim_complaint', 'guardian_scam', 'soc_hub', "
            "'lookalike_registry', 'soc_officer', 'remote_decoy')",
            name="source",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    recipient_id: Mapped[uuid.UUID] = mapped_column(index=True)
    source: Mapped[str] = mapped_column(String(24))
    reporter_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class StoplistEntry(Base):
    """An approved, expiring protection; created only by a second officer's approval."""

    __tablename__ = "stoplist_entries"
    __table_args__ = (
        CheckConstraint("state IN ('active', 'expired', 'removed')", name="state"),
        Index(
            "uq_stoplist_active_recipient",
            "recipient_id",
            unique=True,
            postgresql_where=text("state = 'active'"),
            sqlite_where=text("state = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    recipient_id: Mapped[uuid.UUID] = mapped_column(index=True)
    state: Mapped[str] = mapped_column(String(10), default="active")
    approval_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime] = mapped_column()
    renewals: Mapped[int] = mapped_column(Integer, default=0)
    closed_by: Mapped[str | None] = mapped_column(String(64))
    closed_at: Mapped[datetime | None] = mapped_column()
