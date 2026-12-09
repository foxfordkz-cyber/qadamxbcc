"""Presenter controls for the stage jury guardians: link, status, revoke."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.api.deps import SessionDep
from app.integrations.telegram import jury

router = APIRouter(prefix="/soc/jury-guardian", tags=["soc"])


class JuryLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner_id: uuid.UUID
    start_payload: str
    link: str | None
    expires_at: datetime
    limit: int


class JuryStatus(BaseModel):
    owner_id: uuid.UUID
    joined: int
    consented: int
    limit: int


def _link(request: Request, payload: str) -> str | None:
    username = str(getattr(request.app.state, "guardian_username", "") or "").lstrip("@")
    return f"https://t.me/{username}?start={payload}" if username else None


@router.post("/{owner_id}/link", response_model=JuryLink)
async def issue_link(owner_id: uuid.UUID, request: Request) -> JuryLink:
    """A fresh deep link for the demo client; the front end renders it as a QR code."""
    payload, expires = await jury.issue_token(request.app.state.resources.redis, owner_id)
    return JuryLink(
        owner_id=owner_id,
        start_payload=payload,
        link=_link(request, payload),
        expires_at=expires,
        limit=jury.LIMIT,
    )


@router.get("/{owner_id}", response_model=JuryStatus)
async def status(owner_id: uuid.UUID, session: SessionDep) -> JuryStatus:
    rows = await jury.active(session, owner_id)
    return JuryStatus(
        owner_id=owner_id,
        joined=len(rows),
        consented=sum(1 for row in rows if row.contact_consented_at is not None),
        limit=jury.LIMIT,
    )


@router.delete("/{owner_id}", response_model=JuryStatus)
async def revoke(owner_id: uuid.UUID, request: Request, session: SessionDep) -> JuryStatus:
    """Kill every link and remove every jury guardian immediately."""
    await jury.revoke(session, request.app.state.resources.redis, owner_id)
    return JuryStatus(owner_id=owner_id, joined=0, consented=0, limit=jury.LIMIT)
