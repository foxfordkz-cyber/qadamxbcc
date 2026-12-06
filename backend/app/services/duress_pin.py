"""Confirmation PIN and duress PIN.

Both PINs are stored as salted scrypt hashes. Every check derives BOTH hashes and compares
both in constant time, so neither the time taken nor the code path says which PIN was
typed. A duress PIN never counts as a failed attempt.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Final, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.models.duress import DuressPin

RETURN_AFTER: Final = timedelta(minutes=60)
LOCK_AFTER: Final = 5
LOCK_FOR: Final = timedelta(minutes=15)

Kind = Literal["none", "normal", "duress"]


class PinError(Exception):
    code = "pin_error"


class PinRequiredError(PinError):
    code = "pin_required"


class PinInvalidError(PinError):
    code = "pin_invalid"


class PinLockedError(PinError):
    code = "pin_locked"


class PinSetupError(PinError):
    code = "pins_must_differ"


def _derive(pin: str, salt: str) -> str:
    return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32).hex()


def _aware(value: datetime) -> datetime:
    from datetime import UTC

    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def configured(session: AsyncSession, owner: uuid.UUID) -> bool:
    return await session.get(DuressPin, owner) is not None


async def set_pins(session: AsyncSession, owner: uuid.UUID, *, pin: str, duress_pin: str) -> None:
    if hmac.compare_digest(pin.encode(), duress_pin.encode()):
        raise PinSetupError
    salt = secrets.token_hex(16)
    row = await session.get(DuressPin, owner, with_for_update=True)
    if row is None:
        row = DuressPin(owner_id=owner, salt=salt, normal_hash="", duress_hash="", failures=0)
        session.add(row)
    row.salt = salt
    row.normal_hash = _derive(pin, salt)
    row.duress_hash = _derive(duress_pin, salt)
    row.failures = 0
    row.locked_until = None
    await session.flush()


async def remove_pins(session: AsyncSession, owner: uuid.UUID) -> None:
    row = await session.get(DuressPin, owner, with_for_update=True)
    if row is not None:
        await session.delete(row)
        await session.flush()


async def verify(
    session: AsyncSession, owner: uuid.UUID, pin: str | None, now: datetime | None = None
) -> Kind:
    """Return which PIN was typed. ``none``: the client has no PIN set."""
    now = now or utcnow()
    row = await session.get(DuressPin, owner, with_for_update=True)
    if row is None:
        return "none"
    if row.locked_until and _aware(row.locked_until) > now:
        raise PinLockedError
    if pin is None:
        raise PinRequiredError
    typed = _derive(pin, row.salt)
    is_normal = hmac.compare_digest(typed, row.normal_hash)
    is_duress = hmac.compare_digest(typed, row.duress_hash)
    if not (is_normal or is_duress):
        row.failures += 1
        if row.failures >= LOCK_AFTER:
            row.locked_until = now + LOCK_FOR
            row.failures = 0
        await session.commit()
        raise PinInvalidError
    row.failures = 0
    row.locked_until = None
    await session.flush()
    return "duress" if is_duress else "normal"
