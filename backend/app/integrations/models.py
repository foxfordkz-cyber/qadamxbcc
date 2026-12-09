import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class IntegrationAudit(Base):
    __tablename__ = "integration_audit"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(index=True)
    resource_id: Mapped[uuid.UUID] = mapped_column(index=True)
    correlation_id: Mapped[uuid.UUID] = mapped_column(index=True)
    event: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class TrustedContact(Base):
    __tablename__ = "trusted_contacts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    invitation_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    invitation_expires_at: Mapped[datetime] = mapped_column()
    language: Mapped[str] = mapped_column(String(2))
    alias: Mapped[str] = mapped_column(String(40), default="", server_default="")
    notifications_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
    )
    state: Mapped[str] = mapped_column(String(40), default="CONTACT_PENDING_CONSENT")
    owner_consented_at: Mapped[datetime] = mapped_column(default=utcnow)
    contact_consented_at: Mapped[datetime | None] = mapped_column()
    # Internal delivery address only: never exposed in API responses, audit or logs.
    telegram_chat_id: Mapped[str | None] = mapped_column(String(24))
    # Keyed hash of the number the client typed; the number itself is never stored.
    phone_hash: Mapped[str | None] = mapped_column(String(64))
    phone_verified_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    # The owner's request to remove a consented contact or silence it takes effect only at
    # these times; until then the contact keeps receiving alerts (CHANGE_GRACE in the service).
    revoke_at: Mapped[datetime | None] = mapped_column()
    mute_at: Mapped[datetime | None] = mapped_column()
    # "queued" until the worker has told the contact about the pending change, then "sent"/"failed".
    change_notice: Mapped[str | None] = mapped_column(String(8))
    # A temporary stage guardian who joined through a presenter's jury link: never listed in the
    # client's own guardians, never counted against their limit, erased when it expires.
    is_jury: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class ContactNotification(Base):
    __tablename__ = "contact_notifications"
    __table_args__ = (
        UniqueConstraint("contact_id", "transaction_id", name="uq_contact_transaction"),
        Index("ix_notification_due", "state", "next_attempt_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trusted_contacts.id"))
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), index=True)
    correlation_id: Mapped[uuid.UUID] = mapped_column(default=uuid.uuid4)
    state: Mapped[str] = mapped_column(String(40), default="NOTIFICATION_QUEUED")
    expires_at: Mapped[datetime] = mapped_column()
    claimed_at: Mapped[datetime | None] = mapped_column()
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column()
    message_id: Mapped[str | None] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class GuardianReport(Base):
    __tablename__ = "guardian_reports"
    __table_args__ = (
        UniqueConstraint("owner_id", "idempotency_key", name="uq_guardian_owner_key"),
        UniqueConstraint("owner_id", "content_hash", name="uq_guardian_owner_content"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trusted_contacts.id"))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transactions.id"))
    idempotency_key: Mapped[uuid.UUID] = mapped_column()
    content_hash: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(24))
    description: Mapped[str | None] = mapped_column(String(500))
    state: Mapped[str] = mapped_column(String(32), default="SUBMITTED")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(index=True)

    @property
    def source(self) -> str:
        if self.transaction_id and self.id == uuid.uuid5(self.transaction_id, "saqbol:hold-review"):
            if self.idempotency_key in (
                uuid.uuid5(self.id, "deadline"),
                uuid.uuid5(self.id, "approval_unavailable"),
            ):
                return "guardian_timeout"
            if self.idempotency_key == uuid.uuid5(self.id, "suspicion"):
                return "guardian_signal"
        if self.idempotency_key == uuid.uuid5(self.id, "self-reported"):
            return "self_reported"
        return "trusted_contact" if self.contact_id is not None else "owner_demo"


class BotScanCheck(Base):
    """One bot check. Keyed hashes only: the content and the chat id are never stored."""

    __tablename__ = "bot_scan_checks"
    __table_args__ = (Index("ix_bot_scan_chat_time", "chat_hash", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    chat_hash: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    verdict: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class FamilyNotice(Base):
    """A message to one trusted person about a change in the circle."""

    __tablename__ = "family_notices"
    __table_args__ = (
        UniqueConstraint("contact_id", "subject_id", "kind", name="uq_family_notice"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trusted_contacts.id"))
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trusted_contacts.id"))
    kind: Mapped[str] = mapped_column(String(12))  # approve_new | removal
    state: Mapped[str] = mapped_column(String(8), default="queued")  # queued | sent | failed
    message_id: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class FamilyCodeWord(Base):
    """The family code word stays in the family. Only the client's own hint is stored."""

    __tablename__ = "family_code_words"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    hint: Mapped[str] = mapped_column(String(80))
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
