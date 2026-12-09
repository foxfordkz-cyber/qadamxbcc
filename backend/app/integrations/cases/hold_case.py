"""Deterministic, idempotent SOC case for one held transfer.

The case id is derived from the transaction, so every trigger (client appeal, expired
guardian wait, suspicion, or an unavailable second-confirmation channel) resolves to
the same single case. Financial decisions stay in TransferService.
"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.cases.models import CaseEvent, FraudCase
from app.integrations.cases.schemas import CaseOut
from app.integrations.models import GuardianReport
from app.models import Transaction, TransactionStatus

SYSTEM = uuid.uuid5(uuid.NAMESPACE_URL, "saqbol:guardian-deadline")

Trigger = Literal[
    "appeal", "deadline", "suspicion", "approval_unavailable", "duress", "postponed", "remote_decoy"
]

DESCRIPTIONS: dict[str, str] = {
    "deadline": "Истёк срок ожидания доверенного контакта. Ответ не зарегистрирован.",
    "suspicion": "Доверенный контакт отметил перевод как подозрительный.",
    "appeal": "Клиент сообщает, что сам инициировал перевод и просит проверить задержку.",
    "duress": (
        "ТРЕВОГА: клиент подтвердил перевод тревожным PIN. Клиенту показан обычный успех. "
        "Деньги удержаны, возврат автоматически через 60 минут. Связывайтесь осторожно."
    ),
    "remote_decoy": (
        "Телефоном клиента удалённо управляли (RustDesk/AnyDesk/показ экрана), перевод шёл "
        "новому получателю. Наблюдателю показан обычный успех, деньги не списаны. Получатель "
        "предложен в стоп-лист. Клиенту объяснят после окончания сессии."
    ),
    "postponed": "Отложенный перевод: повторная проверка всё ещё видит риск. Перевод удержан.",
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
    "postponed": "POSTPONED_TRANSFER_ESCALATED",
    "remote_decoy": "REMOTE_DECOY_INCIDENT_OPENED",
}
CATEGORIES: dict[str, str] = {"duress": "duress", "remote_decoy": "remote_access"}
LEGITIMATE = "legitimate_transfer"
ALMATY = timezone(timedelta(hours=5))


def case_key(transaction_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(transaction_id, "saqbol:hold-review")


def postponed_note(until: datetime) -> str:
    return f"Клиент отложил до {until.astimezone(ALMATY):%H:%M}."


async def note_postponed(db: AsyncSession, tx: Transaction, until: datetime) -> None:
    """Show the new time on a case that is already open. The caller commits."""
    report = await db.get(GuardianReport, case_key(tx.id))
    if report and report.description and postponed_note(until) not in report.description:
        report.description = f"{report.description} {postponed_note(until)}"


async def cleared_by_officer(db: AsyncSession, tx: Transaction) -> bool:
    """True only when the officer's latest decision on this hold calls it legitimate."""
    case = await db.get(FraudCase, case_key(tx.id))
    if case is None or case.state not in ("RESOLVED", "CLOSED"):
        return False
    result = await db.scalar(
        select(CaseEvent.result).where(
            CaseEvent.case_id == case.id, CaseEvent.version == case.version
        )
    )
    return result is not None and result.get("reason") == LEGITIMATE


async def open_hold_case(
    db: AsyncSession, tx: Transaction, *, trigger: Trigger, note: str = ""
) -> uuid.UUID:
    key = case_key(tx.id)
    now = utcnow()
    prior = await db.get(FraudCase, key)
    if prior:
        if prior.expires_at <= now:
            raise HTTPException(410, "case_expired")
        return prior.report_id
    if tx.status != (
        TransactionStatus.BLOCKED
        if trigger in ("duress", "remote_decoy")
        else TransactionStatus.COOLING_OFF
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
        category=CATEGORIES.get(trigger, "other"),
        state="SUBMITTED",
        description=f"{DESCRIPTIONS[trigger]} {note}".strip(),
        expires_at=now + timedelta(days=7),
    )
    case = FraudCase(
        id=key,
        report_id=key,
        source=report.source,
        category=CATEGORIES.get(trigger, "other"),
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
