"""Client-chosen safety rules, the credit lock and synthetic loans."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class ClientRules(Base):
    """One row per client. Tightening is stored at once; relaxing waits in ``pending``."""

    __tablename__ = "client_rules"
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    # None means "no limit". A lower number is stricter.
    max_new_recipient_kzt: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    night_transfers_off: Mapped[bool] = mapped_column(default=False)
    credit_lock: Mapped[bool] = mapped_column(default=False)
    # Set while the client is turning the lock off; the lock holds until then.
    credit_lock_off_at: Mapped[datetime | None] = mapped_column()
    # Relaxations that wait for their delay: {field: {"value": ..., "at": iso-utc}}.
    pending: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class SyntheticLoan(Base):
    """A loan from the demo simulator. No money moves; it only feeds the risk signal."""

    __tablename__ = "synthetic_loans"
    __table_args__ = (Index("ix_synthetic_loans_owner_created", "owner_id", "created_at"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str] = mapped_column(String(16))  # consumer_loan | limit_increase
    amount_kzt: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
