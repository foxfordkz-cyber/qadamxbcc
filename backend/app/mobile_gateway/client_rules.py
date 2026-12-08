"""The client's own safety rules, the credit lock and the synthetic loan simulator."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import select

from app.api.deps import SessionDep
from app.db.locks import serialize_sender, serialized_identity
from app.integrations.audit import record
from app.integrations.models import IntegrationAudit
from app.mobile_gateway.app import IdentityDep
from app.mobile_gateway.protection import client
from app.models import Transaction
from app.schemas.transfers import check_pin_format
from app.services import client_rules, duress_pin

Money = Annotated[Decimal, Field(gt=0, le=client_rules.MAX_LOAN_KZT, decimal_places=2)]


class RulesChange(BaseModel):
    """Send only the fields to change. ``max_new_recipient_kzt: null`` removes the limit."""

    model_config = ConfigDict(extra="forbid")
    max_new_recipient_kzt: Money | None = None
    night_transfers_off: bool | None = None


class LockChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["enable", "disable"]


class LoanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["consumer_loan", "limit_increase"]
    amount_kzt: Money


def _money(value: Decimal | None) -> str | None:
    return None if value is None else format(value.quantize(Decimal("0.01")), "f")


def _rules(view: client_rules.RuleView) -> dict[str, Any]:
    return {
        "max_new_recipient_kzt": _money(view.max_new_recipient_kzt),
        "night_transfers_off": view.night_transfers_off,
        "relax_delay_hours": int(client_rules.RELAX_DELAY.total_seconds() // 3600),
        # Relaxations that were accepted but are not in force yet.
        "pending": [
            {"field": field, "value": change["value"], "effective_at": change["at"]}
            for field, change in sorted(view.pending.items())
        ],
    }


def _lock(view: client_rules.RuleView) -> dict[str, Any]:
    return {
        "enabled": view.credit_lock,
        # While set, the lock still holds; it turns off at this time.
        "disable_at": view.credit_lock_off_at if view.credit_lock else None,
    }


def _loan(row: Any) -> dict[str, Any]:
    created: datetime = row.created_at
    return {
        "id": row.id,
        "kind": row.kind,
        "amount_kzt": _money(row.amount_kzt),
        "created_at": created,
        "synthetic": True,
    }


class PinCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    pin: SecretStr

    @field_validator("pin")
    @classmethod
    def _format(cls, value: SecretStr) -> SecretStr:
        checked = check_pin_format(value)
        assert checked is not None
        return checked


class SafeReport(PinCheck):
    transaction_id: UUID


SAFE_EVENT = "DURESS_CLIENT_SAFE"
STILL_EVENT = "DURESS_PIN_AGAIN"


async def _kind(session: Any, owner: UUID, pin: SecretStr) -> str:
    try:
        return await duress_pin.verify(session, owner, pin.get_secret_value())
    except duress_pin.PinError as exc:
        status = {
            duress_pin.PinRequiredError: 422,
            duress_pin.PinInvalidError: 403,
            duress_pin.PinLockedError: 429,
        }.get(type(exc), 400)
        raise HTTPException(status, exc.code) from exc


class PinSetup(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    pin: SecretStr
    duress_pin: SecretStr

    @field_validator("pin", "duress_pin")
    @classmethod
    def _format(cls, value: SecretStr) -> SecretStr:
        checked = check_pin_format(value)
        assert checked is not None
        return checked


def install_client_rules(app: FastAPI) -> None:
    base = "/mobile/v1/protection"

    @app.get(base + "/pin")
    async def pin_state(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        # Only whether PINs are set. Nothing says which of the two is which.
        return {"configured": await duress_pin.configured(session, client(principal))}

    @app.put(base + "/pin")
    async def set_pin(
        body: PinSetup, principal: IdentityDep, session: SessionDep
    ) -> dict[str, Any]:
        owner = client(principal)
        async with serialized_identity(session, owner):
            await serialize_sender(session, owner)
            try:
                await duress_pin.set_pins(
                    session,
                    owner,
                    pin=body.pin.get_secret_value(),
                    duress_pin=body.duress_pin.get_secret_value(),
                )
            except duress_pin.PinSetupError:
                raise HTTPException(422, "pins_must_differ") from None
            await session.commit()
        return {"configured": True}

    @app.post(base + "/pin/unlock")
    async def unlock(body: PinCheck, principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        """Sign-in check with the PIN. The answer looks the same for both PINs, except that
        only the normal PIN lists the silently held transfers the client may mark as safe."""
        owner = client(principal)
        async with serialized_identity(session, owner):
            kind = await _kind(session, owner, body.pin)
            held = list(
                await session.scalars(
                    select(Transaction.id)
                    .where(Transaction.sender_id == owner, Transaction.duress_state == "held")
                    .order_by(Transaction.created_at)
                )
            )
            safe: list[UUID] = []
            for tx_id in held:
                said = await session.scalar(
                    select(IntegrationAudit.id).where(
                        IntegrationAudit.resource_id == tx_id, IntegrationAudit.event == SAFE_EVENT
                    )
                )
                if kind == "duress":
                    record(session, owner, tx_id, tx_id, STILL_EVENT)
                elif kind == "normal" and said is None:
                    safe.append(tx_id)
            await session.commit()
        return {"unlocked": True, "safe_check": safe}

    @app.post(base + "/safe")
    async def report_safe(
        body: SafeReport, principal: IdentityDep, session: SessionDep
    ) -> dict[str, Any]:
        """'I'm safe now'. SOC sees it on the duress incident; the money stays with SOC's
        decision or the automatic return. A duress PIN here is recorded, the screen is the same."""
        owner = client(principal)
        async with serialized_identity(session, owner):
            kind = await _kind(session, owner, body.pin)
            tx = await session.get(Transaction, body.transaction_id)
            if tx is not None and tx.sender_id == owner and tx.duress_state is not None:
                said = await session.scalar(
                    select(IntegrationAudit.id).where(
                        IntegrationAudit.resource_id == tx.id, IntegrationAudit.event == SAFE_EVENT
                    )
                )
                if kind == "duress":
                    record(session, owner, tx.id, tx.id, STILL_EVENT)
                elif kind == "normal" and said is None:
                    record(session, owner, tx.id, tx.id, SAFE_EVENT)
            await session.commit()
        return {"received": True}

    @app.get(base + "/rules")
    async def get_rules(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        return _rules(await client_rules.current(session, client(principal)))

    @app.post(base + "/rules")
    async def change_rules(
        body: RulesChange, principal: IdentityDep, session: SessionDep
    ) -> dict[str, Any]:
        owner = client(principal)
        sent = body.model_fields_set
        if not sent:
            raise HTTPException(422, "no_change")
        if "night_transfers_off" in sent and body.night_transfers_off is None:
            raise HTTPException(422, "night_transfers_off_required")
        async with serialized_identity(session, owner):
            await serialize_sender(session, owner)
            view = await client_rules.set_rules(
                session,
                owner,
                **{
                    key: getattr(body, key)
                    for key in ("max_new_recipient_kzt", "night_transfers_off")
                    if key in sent
                },
            )
            await session.commit()
        return _rules(view)

    @app.get(base + "/credit-lock")
    async def get_lock(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        return _lock(await client_rules.current(session, client(principal)))

    @app.post(base + "/credit-lock")
    async def change_lock(
        body: LockChange, principal: IdentityDep, session: SessionDep
    ) -> dict[str, Any]:
        owner = client(principal)
        async with serialized_identity(session, owner):
            await serialize_sender(session, owner)
            view = await client_rules.set_credit_lock(
                session, owner, enabled=body.action == "enable"
            )
            await session.commit()
        return _lock(view)

    @app.get("/mobile/v1/credit/loans")
    async def list_loans(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        owner = client(principal)
        view = await client_rules.current(session, owner)
        rows = await client_rules.loans(session, owner)
        return {"credit_lock": _lock(view), "loans": [_loan(r) for r in rows]}

    @app.post("/mobile/v1/credit/loans", status_code=201)
    async def take_loan(
        body: LoanRequest, principal: IdentityDep, session: SessionDep
    ) -> dict[str, Any]:
        owner: UUID = client(principal)
        async with serialized_identity(session, owner):
            await serialize_sender(session, owner)
            try:
                loan = await client_rules.open_loan(
                    session, owner, kind=body.kind, amount_kzt=body.amount_kzt
                )
            except client_rules.CreditLockedError:
                raise HTTPException(409, "credit_locked") from None
            await session.commit()
        return _loan(loan)
