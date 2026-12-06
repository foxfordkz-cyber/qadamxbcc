"""Callback tasks and warnings for clients who paid a blocked mule hub."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class OutreachTask(Base):
    """One callback task per (hub, client). Re-marking a hub updates it, never duplicates it."""

    __tablename__ = "outreach_tasks"
    __table_args__ = (
        UniqueConstraint("hub_id", "client_id", name="uq_outreach_hub_client"),
        Index("ix_outreach_queue", "state", "priority"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    hub_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    via: Mapped[str] = mapped_column(String(8))  # hub | drop
    drop_id: Mapped[uuid.UUID | None] = mapped_column()
    payments: Mapped[int] = mapped_column()
    total_kzt: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    last_paid_at: Mapped[datetime] = mapped_column()
    priority: Mapped[int] = mapped_column()
    state: Mapped[str] = mapped_column(String(8), default="open")  # open | done
    outcome: Mapped[str | None] = mapped_column(String(16))
    closed_by: Mapped[str | None] = mapped_column(String(64))
    closed_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class OutreachNotice(Base):
    """One Telegram warning to one consented trusted contact for one task."""

    __tablename__ = "outreach_notices"
    __table_args__ = (UniqueConstraint("task_id", "contact_id", name="uq_outreach_task_contact"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("outreach_tasks.id"), index=True)
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trusted_contacts.id"))
    state: Mapped[str] = mapped_column(String(8), default="queued")  # queued | sent | failed
    message_id: Mapped[str | None] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column()
