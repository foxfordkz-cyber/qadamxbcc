"""Hashed confirmation PIN and duress PIN, one row per client."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class DuressPin(Base):
    __tablename__ = "duress_pins"
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    salt: Mapped[str] = mapped_column(String(32))
    normal_hash: Mapped[str] = mapped_column(String(64))
    duress_hash: Mapped[str] = mapped_column(String(64))
    failures: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
