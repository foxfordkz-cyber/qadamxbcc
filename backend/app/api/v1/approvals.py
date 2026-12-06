"""Four-eyes endpoints for the SOC console and the audit-chain verifier."""

import uuid
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.deps import EngineDep, SessionDep
from app.api.v1 import returns
from app.api.v1.transfers import _http
from app.models.governance import APPROVED, REJECTED, SocApproval
from app.schemas.returns import ReturnReview
from app.schemas.soc import RecipientFlagRequest
from app.services import audit_chain, four_eyes, recipient_flags, stoplist
from app.services.transfers import DomainError

router = APIRouter(tags=["four-eyes"])
Officer = Annotated[str | None, Header(alias="X-SOC-Officer")]


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(None, min_length=1, max_length=200)


@router.get("/soc/approvals", response_model=list[four_eyes.ApprovalOut])
async def list_approvals(
    session: SessionDep,
    state: Literal["pending_approval", "approved", "rejected"] = "pending_approval",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[four_eyes.ApprovalOut]:
    rows = await session.scalars(
        select(SocApproval)
        .where(SocApproval.state == state)
        .order_by(SocApproval.proposed_at, SocApproval.id)
        .limit(limit)
    )
    return [four_eyes.out(row) for row in rows]


@router.get("/soc/approvals/{approval_id}", response_model=four_eyes.ApprovalOut)
async def approval_detail(approval_id: uuid.UUID, session: SessionDep) -> four_eyes.ApprovalOut:
    row = await session.get(SocApproval, approval_id, populate_existing=True)
    if row is None:
        raise HTTPException(404, "approval_not_found")
    return four_eyes.out(row)


@router.post("/soc/approvals/{approval_id}/approve", response_model=four_eyes.ApprovalOut)
async def approve(
    approval_id: uuid.UUID,
    body: Decision,
    session: SessionDep,
    engine: EngineDep,
    request: Request,
    officer: Officer = None,
) -> four_eyes.ApprovalOut:
    try:
        actor = four_eyes.officer(officer)
        candidate = await session.get(SocApproval, approval_id, populate_existing=True)
        if candidate and candidate.kind == stoplist.KIND and stoplist.barred(candidate, actor):
            raise four_eyes.ApprovalError(403, "self_approval_refused")
        row = await four_eyes.claim(session, approval_id, APPROVED, actor, body.note)
        payload = dict(row.payload)
        if row.kind == "lift_flag":
            await recipient_flags.set_flag(
                session,
                engine.graph,
                row.subject_id,
                RecipientFlagRequest(
                    flagged=False,
                    note=str(payload["note"]),
                    request_id=row.id,
                    expected_version=cast(int, payload["version"]),
                ),
                actor,
            )
        elif row.kind == stoplist.KIND:
            await stoplist.activate(session, row, actor)
            await session.commit()
        else:
            service = returns.test_client(request, session)
            await service.review(
                row.subject_id,
                ReturnReview(
                    confirmed=True,
                    decision="clear",
                    stage=cast(Literal["reported", "appealed"], payload["stage"]),
                ),
                f"{row.proposed_by}+{actor}",
            )
            await session.commit()
        await session.refresh(row)
        return four_eyes.out(row)
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc
    except recipient_flags.FlagError as exc:
        await session.rollback()
        raise HTTPException(exc.status, exc.code) from exc
    except DomainError as exc:
        await session.rollback()
        raise _http(exc) from exc


@router.post("/soc/approvals/{approval_id}/reject", response_model=four_eyes.ApprovalOut)
async def reject(
    approval_id: uuid.UUID, body: Decision, session: SessionDep, officer: Officer = None
) -> four_eyes.ApprovalOut:
    try:
        row = await four_eyes.claim(
            session, approval_id, REJECTED, four_eyes.officer(officer), body.note
        )
        await session.commit()
        await session.refresh(row)
        return four_eyes.out(row)
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.get("/audit/verify", response_model=audit_chain.ChainVerdict)
async def verify_chain(session: SessionDep) -> audit_chain.ChainVerdict:
    return await audit_chain.verify(session)
