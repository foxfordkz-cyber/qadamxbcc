"""Verifiable client receipts for protective transfer decisions.

A hold or block is appended to the hash-chained audit ledger in the same transaction that
records the decision; its resolution (cancel, release or a block at release) is appended
the same way. Records carry ids, the amount, reason codes and who acted, never names or
account numbers. The client's receipt is a statement derived only from those records and
signed with Ed25519; a public check confirms the signature and that the chain is intact up
to the record, and reveals only the decision, the date and an amount band.
"""

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Transaction, TransactionStatus
from app.models.governance import AuditChain, TransferReceipt
from app.services import audit_chain

DECISION = "transfer_decision"
RESOLUTION = "transfer_resolution"
DOMAIN = b"saq-bol/transfer-receipt/v1\n"
SHORT = 12
KZ = timezone(timedelta(hours=5))
TOKEN = re.compile(r"^(?P<code>[A-Za-z0-9_-]{22})\.(?P<short>[0-9a-fA-F]{12})$")

Decision = Literal["hold", "block"]
Outcome = Literal["held", "released", "cancelled", "blocked"]
Actor = Literal["bank", "client", "trusted_contact", "officer", "timer"]
AmountBand = Literal["lt_50k", "50k_200k", "200k_1m", "gte_1m"]
Status = Literal["genuine", "altered", "not_found"]

# Who ended the pause, by the code of the final lifecycle event.
ACTORS: dict[str, Actor] = {
    "CUSTOMER_CANCELLED": "client",
    "QUESTIONNAIRE_PASSED": "client",
    "TRUSTED_CONTACT_SUSPICION": "trusted_contact",
    "QUESTIONNAIRE_RED_FLAG": "bank",
    "RECIPIENT_FLAGGED_AT_RELEASE": "bank",
    "RELEASE_NETWORK_BLOCKED": "bank",
    "DURESS_AUTO_RETURNED": "timer",
    "DURESS_OFFICER_RETURNED": "officer",
}
OUTCOMES: dict[TransactionStatus, Outcome] = {
    TransactionStatus.APPROVED: "released",
    TransactionStatus.CANCELLED: "cancelled",
    TransactionStatus.BLOCKED: "blocked",
}


class Statement(BaseModel):
    """What the bank signs. Derived from the chain records only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    v: Literal[1] = 1
    issuer: Literal["saq-bol"] = "saq-bol"
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")
    operation: UUID
    amount: str = Field(pattern=r"^\d+\.\d{2}$")
    currency: Literal["KZT"] = "KZT"
    decision: Decision
    decided_at: str
    reasons: list[str]
    outcome: Outcome
    actor: Actor
    resolution_code: str | None = None
    resolved_at: str | None = None
    record: str = Field(pattern="^[0-9a-f]{64}$")
    key: str = Field(pattern="^[0-9a-f]{16}$")


class PublicCheck(BaseModel):
    """The public answer for a QR code. Nothing that identifies a person or an account."""

    status: Status
    decision: Decision | None = None
    outcome: Outcome | None = None
    date: str | None = None
    amount_band: AmountBand | None = None
    record: str | None = None


def key_id(public_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()[:16]


def payload(statement: Statement) -> bytes:
    return DOMAIN + audit_chain.canonical(statement.model_dump(mode="json")).encode()


def verify_signature(public_hex: str, statement: Statement, signature: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(
            bytes.fromhex(signature), payload(statement)
        )
    except (InvalidSignature, ValueError):
        return False
    return statement.key == key_id(public_hex)


class ReceiptSigner:
    """Ed25519 key for receipts.

    A configured secret gives a stable key (seed = SHA-256 of the secret) and is then the
    only key a check accepts. Without one the key is generated per process; each jury
    room builds its own gateway and therefore its own key. Its public half is stored with
    every signature so a receipt still verifies after a restart of a persistent stand.
    """

    def __init__(self, secret: str = "") -> None:
        self.configured = bool(secret)
        seed = hashlib.sha256(secret.encode()).digest() if secret else secrets.token_bytes(32)
        self._key = Ed25519PrivateKey.from_private_bytes(seed)
        self.public_hex = self._key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
        self.key_id = key_id(self.public_hex)

    def sign(self, statement: Statement) -> str:
        return self._key.sign(payload(statement)).hex()

    def trusted(self, stored_public: str | None) -> str:
        """The public key a stored signature must verify against."""
        if self.configured or not stored_public:
            return self.public_hex
        return stored_public


def _money(amount: Decimal) -> str:
    return format(Decimal(amount).quantize(Decimal("0.01")), "f")


async def anchor_decision(session: AsyncSession, tx: Transaction, reasons: list[str]) -> None:
    """Chain a hold or block in the caller's transaction, before it commits."""
    if tx.status not in (TransactionStatus.COOLING_OFF, TransactionStatus.BLOCKED):
        return
    code = secrets.token_urlsafe(16)
    digest = await audit_chain.append(
        session,
        DECISION,
        tx.id,
        {
            "receipt": code,
            "decision": "hold" if tx.status is TransactionStatus.COOLING_OFF else "block",
            "amount": _money(tx.amount),
            "currency": tx.currency,
            "decided_at": tx.created_at.isoformat(),
            "reasons": list(dict.fromkeys(reasons)),
        },
    )
    session.add(TransferReceipt(transaction_id=tx.id, code=code, decision_hash=digest))


async def anchor_resolution(session: AsyncSession, tx: Transaction, code: str) -> None:
    """Chain how a paused transfer ended. No-op for transfers without a decision record."""
    outcome = OUTCOMES.get(tx.status)
    receipt = await session.get(TransferReceipt, tx.id, with_for_update=True)
    if outcome is None or receipt is None or receipt.resolution_hash is not None:
        return
    resolved_at = tx.resolved_at or tx.updated_at
    receipt.resolution_hash = await audit_chain.append(
        session,
        RESOLUTION,
        tx.id,
        {
            "receipt": receipt.code,
            "outcome": outcome,
            "actor": ACTORS.get(code, "bank"),
            "code": code,
            "resolved_at": resolved_at.isoformat(),
        },
    )


@dataclass(frozen=True)
class Anchored:
    receipt: TransferReceipt
    decision: AuditChain
    resolution: AuditChain | None

    @property
    def latest(self) -> AuditChain:
        return self.resolution or self.decision

    def stage(self, record_hash: str | None) -> AuditChain | None:
        return next(
            (
                r
                for r in (self.decision, self.resolution)
                if r is not None and r.hash == record_hash
            ),
            None,
        )


def _belongs(row: AuditChain, source: str, receipt: TransferReceipt) -> bool:
    record = row.record if isinstance(row.record, dict) else {}
    data = record.get("data")
    return (
        record.get("source") == source
        and record.get("ref_id") == str(receipt.transaction_id)
        and isinstance(data, dict)
        and data.get("receipt") == receipt.code
    )


async def anchored(session: AsyncSession, receipt: TransferReceipt) -> Anchored | None:
    """The chain records of this receipt, or None when they are missing or do not match."""
    wanted = [h for h in (receipt.decision_hash, receipt.resolution_hash) if h]
    rows = {
        row.hash: row
        for row in await session.scalars(select(AuditChain).where(AuditChain.hash.in_(wanted)))
    }
    decision = rows.get(receipt.decision_hash)
    resolution = rows.get(receipt.resolution_hash) if receipt.resolution_hash else None
    if decision is None or not _belongs(decision, DECISION, receipt):
        return None
    if receipt.resolution_hash and (
        resolution is None
        or not _belongs(resolution, RESOLUTION, receipt)
        or resolution.seq <= decision.seq
    ):
        return None
    return Anchored(receipt, decision, resolution)


async def intact(session: AsyncSession, records: Anchored) -> bool:
    return await audit_chain.intact_through(session, records.latest.seq)


def statement(records: Anchored, upto: AuditChain, key: str) -> Statement | None:
    """The signed statement as of ``upto`` (the decision or the resolution record)."""
    decided: dict[str, Any] = records.decision.record["data"]
    resolved: dict[str, Any] | None = (
        records.resolution.record["data"]
        if records.resolution is not None and upto is records.resolution
        else None
    )
    try:
        decision: Decision = decided["decision"]
        return Statement(
            code=records.receipt.code,
            operation=records.receipt.transaction_id,
            amount=decided["amount"],
            currency=decided["currency"],
            decision=decision,
            decided_at=decided["decided_at"],
            reasons=list(decided["reasons"]),
            outcome=(
                resolved["outcome"] if resolved else ("held" if decision == "hold" else "blocked")
            ),
            actor=resolved["actor"] if resolved else "bank",
            resolution_code=resolved["code"] if resolved else None,
            resolved_at=resolved["resolved_at"] if resolved else None,
            record=upto.hash,
            key=key,
        )
    except (KeyError, TypeError, ValidationError):
        return None


def short(record_hash: str) -> str:
    return record_hash[:SHORT].upper()


def check_path(code: str, record_hash: str) -> str:
    return f"/r/{code}.{record_hash[:SHORT]}"


def amount_band(amount: str) -> AmountBand:
    value = Decimal(amount)
    if value < 50_000:
        return "lt_50k"
    if value < 200_000:
        return "50k_200k"
    if value < 1_000_000:
        return "200k_1m"
    return "gte_1m"


def local_date(moment: str) -> str:
    parsed = datetime.fromisoformat(moment)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(KZ).date().isoformat()


async def check(session: AsyncSession, token: str, signer: ReceiptSigner) -> PublicCheck:
    """Answer a public QR check. Cost: one indexed lookup and one prefix walk of the chain."""
    match = TOKEN.fullmatch(token)
    if match is None:
        return PublicCheck(status="not_found")
    receipt = await session.scalar(
        select(TransferReceipt).where(TransferReceipt.code == match["code"])
    )
    # A code reaches a client only together with a signature (see the receipt route).
    if receipt is None or receipt.signature is None:
        return PublicCheck(status="not_found")
    altered = PublicCheck(status="altered")
    records = await anchored(session, receipt)
    if records is None:
        return altered
    presented = match["short"].lower()
    if not any(
        r is not None and r.hash.startswith(presented)
        for r in (records.decision, records.resolution)
    ):
        return altered
    signed = records.stage(receipt.signed_hash)
    public = signer.trusted(receipt.public_key)
    document = statement(records, signed, key_id(public)) if signed else None
    if (
        document is None
        or not verify_signature(public, document, receipt.signature)
        or not await intact(session, records)
    ):
        return altered
    current = statement(records, records.latest, document.key)
    if current is None:
        return altered
    return PublicCheck(
        status="genuine",
        decision=current.decision,
        outcome=current.outcome,
        date=local_date(current.decided_at),
        amount_band=amount_band(current.amount),
        record=short(records.latest.hash),
    )
