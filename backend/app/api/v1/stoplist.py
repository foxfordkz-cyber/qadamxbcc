"""SOC API for the shared recipient stop-list; adding an entry needs a second officer."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.deps import SessionDep
from app.models import Account
from app.models.governance import StoplistEntry
from app.services import four_eyes, stoplist

router = APIRouter(prefix="/soc/stoplist", tags=["stoplist"])
Officer = Annotated[str | None, Header(alias="X-SOC-Officer")]


class EntryOut(BaseModel):
    id: uuid.UUID
    recipient_id: uuid.UUID
    state: Literal["active", "expired", "removed"]
    reporters: int
    created_at: datetime
    expires_at: datetime
    expires_in_seconds: int
    renewals: int
    closed_by: str | None = None
    closed_at: datetime | None = None


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_id: uuid.UUID
    note: str = Field(min_length=1, max_length=200)


class RegistryHit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_id: uuid.UUID
    registry_ref: str = Field(min_length=3, max_length=120, pattern=r"^[^\x00-\x1f]*$")


class Removal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(min_length=1, max_length=200)


async def entry_out(session: SessionDep, entry: StoplistEntry) -> EntryOut:
    return EntryOut(
        id=entry.id,
        recipient_id=entry.recipient_id,
        state=entry.state,  # type: ignore[arg-type]
        reporters=await stoplist.reporters(session, entry.recipient_id),
        created_at=entry.created_at,
        expires_at=entry.expires_at,
        expires_in_seconds=stoplist.expires_in(entry) if entry.state == "active" else 0,
        renewals=entry.renewals,
        closed_by=entry.closed_by,
        closed_at=entry.closed_at,
    )


async def _known(session: SessionDep, recipient: uuid.UUID) -> None:
    if await session.get(Account, recipient) is None:
        raise HTTPException(404, "account_not_found")


@router.get("", response_model=list[EntryOut])
async def list_entries(
    session: SessionDep,
    state: Literal["active", "expired", "removed", "all"] = "active",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[EntryOut]:
    await stoplist.expire_due(session)
    stmt = select(StoplistEntry).order_by(StoplistEntry.created_at.desc()).limit(limit)
    if state != "all":
        stmt = stmt.where(StoplistEntry.state == state)
    return [await entry_out(session, e) for e in await session.scalars(stmt)]


@router.post("/propose", response_model=four_eyes.ApprovalOut, status_code=202)
async def propose(
    body: Proposal, session: SessionDep, officer: Officer = None
) -> four_eyes.ApprovalOut:
    try:
        actor = four_eyes.officer(officer)
        await _known(session, body.recipient_id)
        if await stoplist.active_entry(session, body.recipient_id):
            raise four_eyes.ApprovalError(409, "stoplist_entry_active")
        await stoplist.signal(session, body.recipient_id, "soc_officer", actor)
        row = await four_eyes.propose(
            session,
            stoplist.KIND,
            body.recipient_id,
            {"note": body.note, "sources": ["soc_officer"], "officer_keys": []},
            actor,
            commit=False,
        )
        if row.proposed_by == stoplist.SYSTEM:
            await stoplist.consider(session, body.recipient_id)
        await session.commit()
        return four_eyes.out(row)
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.post("/registry", response_model=dict[str, object])
async def registry_hit(
    body: RegistryHit, session: SessionDep, response: Response, officer: Officer = None
) -> dict[str, object]:
    """A lookalike-domain / Telegram registry match tied to a recipient is a verified signal."""
    try:
        four_eyes.officer(officer)
        await _known(session, body.recipient_id)
        proposal = await stoplist.feed(
            session, body.recipient_id, "lookalike_registry", f"registry:{body.registry_ref}"
        )
        await session.commit()
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc
    response.status_code = status.HTTP_202_ACCEPTED if proposal else status.HTTP_200_OK
    return {"proposal_id": str(proposal.id) if proposal else None}


@router.post("/{recipient_id}/renew", response_model=EntryOut)
async def renew(recipient_id: uuid.UUID, session: SessionDep, officer: Officer = None) -> EntryOut:
    try:
        return await entry_out(
            session, await stoplist.renew(session, recipient_id, four_eyes.officer(officer))
        )
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.post("/{recipient_id}/remove", response_model=EntryOut)
async def remove(
    recipient_id: uuid.UUID, body: Removal, session: SessionDep, officer: Officer = None
) -> EntryOut:
    try:
        entry = await stoplist.remove(session, recipient_id, four_eyes.officer(officer), body.note)
        return await entry_out(session, entry)
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc
