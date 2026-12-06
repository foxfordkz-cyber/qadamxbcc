"""Deterministic, idempotent SOC case for one held transfer.

The case id is derived from the transaction, so every trigger (client appeal, expired
guardian wait, suspicion, or an unavailable second-confirmation channel) resolves to
the same single case. Financial decisions stay in TransferService.
"""

import hashlib
import uuid
from datetime import timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.cases.models import CaseEvent, FraudCase
from app.integrations.cases.schemas import CaseOut
from app.integrations.models import GuardianReport
from app.models import Transaction, TransactionStatus

SYSTEM = uuid.uuid5(uuid.NAMESPACE_URL, "saqbol:guardian-deadline")

Trigger = Literal["appeal", "deadline", "suspicion", "approval_unavailable", "duress"]

DESCRIPTIONS: dict[str, str] = {
    "deadline": "Истёк срок ожидания доверенного контакта. Ответ не зарегистрирован.",
    "suspicion": "Доверенный контакт отметил перевод как подозрительный.",
    "appeal": "Клиент сообщает, что сам инициировал перевод и просит проверить задержку.",
    "duress": (
        "ТРЕВОГА: клиент подтвердил перевод тревожным PIN. Клиенту показан обычный успех. "
        "Деньги удержаны, возврат автоматически через 60 минут. Связывайтесь осторожно."
    ),
    "approval_unavailable": (
        "Второе подтверждение недоступно: канал доверенного контакта не настроен. "
        "Перевод удержан, дело передано сотруднику."
    ),
}
AUDIT_EVENTS: dict[str, str] = {
    "deadline": "GUARDIAN_WAIT_EXPIRED",
    "suspicion": "GUARDIAN_SUSPICION_ESCALATED",
    "appeal": "CLIENT_REVIEW_REQUESTED",
    "approval_unavailable": "GUARDIAN_APPROVAL_UNAVAILABLE_ESCALATED",
    "duress": "DURESS_INCIDENT_OPENED",
}


def case_key(transaction_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(transaction_id, "saqbol:hold-review")


async def open_hold_case(db: AsyncSession, tx: Transaction, *, trigger: Trigger) -> uuid.UUID:
    key = case_key(tx.id)
    now = utcnow()
    prior = await db.get(FraudCase, key)
    if prior:
        if prior.expires_at <= now:
            raise HTTPException(410, "case_expired")
        return prior.report_id
    if tx.status != (
        TransactionStatus.BLOCKED if trigger == "duress" else TransactionStatus.COOLING_OFF
    ):
        raise HTTPException(409, "transfer_not_held")
    automated = trigger != "appeal"
    digest = hashlib.sha256(key.bytes).hexdigest()
    report = GuardianReport(
        id=key,
        owner_id=tx.sender_id,
        transaction_id=tx.id,
        idempotency_key=uuid.uuid5(key, trigger),
        content_hash=digest,
        category="duress" if trigger == "duress" else "other",
        state="SUBMITTED",
        description=DESCRIPTIONS[trigger],
        expires_at=now + timedelta(days=7),
    )
    case = FraudCase(
        id=key,
        report_id=key,
        source=report.source,
        category="duress" if trigger == "duress" else "other",
        state="NEW",
        version=1,
        created_at=now,
        status_since=now,
        expires_at=report.expires_at,
    )
    event = CaseEvent(
        case_id=key,
        version=1,
        key=key,
        actor_id=SYSTEM if automated else tx.sender_id,
        actor_role="system" if automated else "owner",
        request_hash=digest,
        code="OPENED",
        state="NEW",
        result={"case": CaseOut.model_validate(case).model_dump(mode="json"), "reason": None},
    )
    try:
        db.add_all([report, case])
        await db.flush()
        db.add(event)
        record(db, tx.sender_id, key, key, AUDIT_EVENTS[trigger])
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if not await db.get(FraudCase, key):
            raise
    return key
