"""Self-reported money-mule requests.

A client who was asked to receive or forward someone else's money can freeze only the
incoming sums they name (the existing disputed-credit reserve) and open one SOC case in a
single step. The dated confirmation code shows that the client reported it themselves.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import EngineDep, SessionDep
from app.api.v1.transfers import _http
from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.cases.models import CaseEvent, FraudCase
from app.integrations.cases.schemas import CaseOut
from app.integrations.models import GuardianReport, IntegrationAudit
from app.mobile_gateway.app import Identity, IdentityDep
from app.models import Transaction
from app.schemas.returns import ReturnAction
from app.services import demo_funds
from app.services.payment_returns import ReturnService
from app.services.transfers import DomainError

MAX_PAYMENTS = 10
DAILY_LIMIT = 3
FREEZE_EVENT = "SELF_REPORTED_FREEZE"
RECEIPT_EVENT = "SELF_REPORT_RECEIPT"
# Crockford base32 without I, L, O, U: easy to read aloud on the phone to 505.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


class Answers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asked_to_receive: bool
    asked_to_forward: bool
    promised_reward: bool
    knows_sender: bool


class MuleReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID
    answers: Answers
    original_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_PAYMENTS)
    confirmed: Literal[True]

    @field_validator("original_ids")
    @classmethod
    def distinct(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate payment")
        return value


def report_key(owner: uuid.UUID, request_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(owner, f"saqbol:self-report:{request_id}")


def receipt_key(case_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(case_id, "saqbol:self-report-receipt")


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(10))
    return f"SB-{raw[:5]}-{raw[5:]}"


def normalize(code: str) -> str:
    plain = "".join(c for c in code.upper() if c.isalnum())
    if len(plain) == 12 and plain.startswith("SB"):
        # Only the full form carries the prefix; a bare 10-character code may start with SB.
        plain = plain[2:]
    plain = plain.replace("O", "0").replace("I", "1").replace("L", "1")
    return f"SB-{plain[:5]}-{plain[5:]}" if len(plain) == 10 else ""


def description(answers: Answers, count: int) -> str:
    said = []
    if answers.asked_to_receive:
        said.append("просили принять деньги на свой счёт")
    if answers.asked_to_forward:
        said.append("просили переслать деньги дальше")
    if answers.promised_reward:
        said.append("обещали вознаграждение")
    said.append("отправителя знает" if answers.knows_sender else "отправителя не знает")
    return (
        "Клиент сам сообщил о просьбе принять или переслать деньги: "
        + ", ".join(said)
        + f". Заморожено поступлений: {count}."
    )


async def confirmation(db: AsyncSession, case: FraudCase, owner: uuid.UUID) -> dict[str, Any]:
    receipt = await db.get(IntegrationAudit, receipt_key(case.id))
    if receipt is None:
        raise HTTPException(404, "self_report_not_found")
    rows = (
        await db.execute(
            select(Transaction.id, Transaction.amount)
            .join(IntegrationAudit, IntegrationAudit.correlation_id == Transaction.id)
            .where(
                IntegrationAudit.resource_id == case.id,
                IntegrationAudit.event == FREEZE_EVENT,
            )
            .order_by(Transaction.created_at, Transaction.id)
        )
    ).all()
    reserved = sum((amount for _, amount in rows), Decimal("0.00"))
    available = max(
        Decimal(0),
        await demo_funds.posted_balance(db, owner) - await demo_funds.disputed_total(db, owner),
    )
    return {
        "case_id": case.id,
        "report_id": case.report_id,
        "source": case.source,
        "state": case.state,
        "reported_at": receipt.created_at,
        "code": receipt.event.removeprefix(RECEIPT_EVENT + ":"),
        "payments": [{"original_id": i, "amount": format(a, ".2f")} for i, a in rows],
        "reserved_kzt": format(reserved, ".2f"),
        "available_kzt": format(available, ".2f"),
        "phone": "505",
    }


def install_mule_report(app: FastAPI) -> None:
    base = "/mobile/v1/wallet/mule-report"

    def client(principal: Identity) -> uuid.UUID:
        if principal.role != "client":
            raise HTTPException(403, "client_required")
        return principal.subject

    @app.get(base + "/incoming")
    async def incoming(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        page = await ReturnService(session, client(principal)).incoming()
        return {"items": [item.model_dump(mode="json") for item in page.items]}

    @app.get(base)
    async def mine(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        owner = client(principal)
        cases = (
            await session.scalars(
                select(FraudCase)
                .join(GuardianReport, GuardianReport.id == FraudCase.report_id)
                .where(
                    GuardianReport.owner_id == owner,
                    FraudCase.source == "self_reported",
                    FraudCase.expires_at > utcnow(),
                )
                .order_by(FraudCase.created_at.desc())
                .limit(5)
            )
        ).all()
        return {"items": [await confirmation(session, c, owner) for c in cases]}

    @app.post(base)
    async def submit(
        body: MuleReport, principal: IdentityDep, session: SessionDep, engine: EngineDep
    ) -> dict[str, Any]:
        owner = client(principal)
        key = report_key(owner, body.request_id)
        prior = await session.get(FraudCase, key)
        if prior is not None:
            return await confirmation(session, prior, owner)
        today = await session.scalar(
            select(func.count())
            .select_from(GuardianReport)
            .where(
                GuardianReport.owner_id == owner,
                GuardianReport.category == "money_mule",
                GuardianReport.created_at > utcnow() - timedelta(days=1),
            )
        )
        if (today or 0) >= DAILY_LIMIT:
            raise HTTPException(429, "self_report_daily_limit")
        service = ReturnService(session, owner)
        try:
            # Check every named payment before freezing any of them.
            for original in body.original_ids:
                await service.detail(original)
            for original in body.original_ids:
                await service.act(
                    original, ReturnAction(action="report_redirect", confirmed=True), engine
                )
        except DomainError as exc:
            raise _http(exc) from exc
        now = utcnow()
        text = description(body.answers, len(body.original_ids))
        digest = hashlib.sha256(key.bytes + text.encode()).hexdigest()
        report = GuardianReport(
            id=key,
            owner_id=owner,
            idempotency_key=uuid.uuid5(key, "self-reported"),
            content_hash=digest,
            category="money_mule",
            state="SUBMITTED",
            description=text,
            created_at=now,
            expires_at=now + timedelta(days=30),
        )
        case = FraudCase(
            id=key,
            report_id=key,
            source=report.source,
            category="money_mule",
            state="NEW",
            version=1,
            created_at=now,
            status_since=now,
            expires_at=now + timedelta(days=30),
        )
        try:
            session.add_all([report, case])
            await session.flush()
            session.add(
                CaseEvent(
                    case_id=key,
                    version=1,
                    key=key,
                    actor_id=owner,
                    actor_role="owner",
                    request_hash=digest,
                    code="OPENED",
                    state="NEW",
                    result={
                        "case": CaseOut.model_validate(case).model_dump(mode="json"),
                        "reason": None,
                    },
                )
            )
            for original in body.original_ids:
                record(session, owner, key, original, FREEZE_EVENT)
            session.add(
                IntegrationAudit(
                    id=receipt_key(key),
                    owner_id=owner,
                    resource_id=key,
                    correlation_id=key,
                    event=f"{RECEIPT_EVENT}:{new_code()}",
                    created_at=now,
                )
            )
            await session.commit()
        except IntegrityError:
            await session.rollback()
        stored = await session.get(FraudCase, key)
        if stored is None:
            raise HTTPException(409, "self_report_conflict")
        return await confirmation(session, stored, owner)

    @app.get("/mobile/v1/self-reports/verify")
    async def verify(
        principal: IdentityDep,
        session: SessionDep,
        code: str = Query(min_length=10, max_length=24),
    ) -> dict[str, Any]:
        if principal.role not in ("client", "admin"):
            raise HTTPException(403, "mobile_role_forbidden")
        wanted = normalize(code)
        receipt = (
            await session.scalar(
                select(IntegrationAudit).where(
                    IntegrationAudit.event == f"{RECEIPT_EVENT}:{wanted}"
                )
            )
            if wanted
            else None
        )
        if receipt is None or (
            principal.role == "client" and receipt.owner_id != principal.subject
        ):
            return {"valid": False}
        case = await session.get(FraudCase, receipt.resource_id)
        if case is None:
            return {"valid": False}
        result = await confirmation(session, case, receipt.owner_id)
        return {"valid": True, **result}

    @app.get("/mobile/v1/self-reports/{case_id}")
    async def for_officer(
        case_id: uuid.UUID, principal: IdentityDep, session: SessionDep
    ) -> dict[str, Any]:
        if principal.role != "admin":
            raise HTTPException(403, "soc_required")
        case = await session.get(FraudCase, case_id)
        if case is None or case.source != "self_reported":
            raise HTTPException(404, "self_report_not_found")
        report = await session.get(GuardianReport, case.report_id)
        if report is None:
            raise HTTPException(404, "self_report_not_found")
        return {**await confirmation(session, case, report.owner_id), "summary": report.description}
