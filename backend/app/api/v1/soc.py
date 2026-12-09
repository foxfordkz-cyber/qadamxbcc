import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text

from app.api.deps import EngineDep, SessionDep
from app.models import Transaction, TransactionStatus
from app.models.outreach import OutreachTask
from app.schemas.funds_trace import FundsTrace
from app.schemas.soc import (
    FeedResponse,
    GraphResponse,
    RecipientFlagRequest,
    RecipientFlagResponse,
    RecipientFlagState,
)
from app.schemas.transfers import BankSessionObservation
from app.services import duress as duress_hold
from app.services import (
    four_eyes,
    network_context,
    outreach,
    recipient_flags,
    soc,
    submission_limits,
)
from app.services.edge_receipts import EdgeReceipts, edge_receipts
from app.services.funds_trace import funds_trace
from app.services.graph import GraphStore
from app.services.recipient_lookback import PriorReceipts, prior_receipts
from app.services.trace_anchors import TraceAnchors, recent_anchors
from app.services.transfers import NotFoundError, hydrate_graph

router = APIRouter(prefix="/soc", tags=["soc"])


@router.get("/transfers/{transaction_id}/edge-receipts", response_model=EdgeReceipts)
async def inspect_edge(
    transaction_id: uuid.UUID,
    source: uuid.UUID,
    target: uuid.UUID,
    session: SessionDep,
    response: Response,
) -> EdgeReceipts:
    response.headers["Cache-Control"] = "no-store"
    result = await edge_receipts(session, transaction_id, source, target)
    if result is None:
        raise HTTPException(404, "case_edge_not_found")
    return result


@router.get("/accounts/{account_id}/trace-anchors", response_model=TraceAnchors)
async def trace_anchors(
    account_id: uuid.UUID, session: SessionDep, response: Response
) -> TraceAnchors:
    """Up to eight settled KZT receipts among the last 64 transfers to this account."""
    response.headers["Cache-Control"] = "no-store"
    return await recent_anchors(session, account_id)


@router.get("/transfers/{transaction_id}/funds-trace", response_model=FundsTrace)
async def trace_transfer(
    transaction_id: uuid.UUID, session: SessionDep, response: Response
) -> FundsTrace:
    """One amount-conserving, time-ordered allocation through later approved payments."""
    response.headers["Cache-Control"] = "no-store"
    result = await funds_trace(session, transaction_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "transaction_not_found")
    return result


@router.post("/session-observations", status_code=204)
async def record_bank_session(
    payload: BankSessionObservation, session: SessionDep, request: Request
) -> Response:
    if not request.app.state.settings.soc_api_key:
        raise HTTPException(403, "bank_session_gateway_disabled")
    await network_context.ingest(session, payload)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/feed", response_model=FeedResponse)
async def soc_feed(
    session: SessionDep,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    q: Annotated[
        str | None,
        Query(
            max_length=128,
            pattern=r"^[^\x00]*$",
            description="Party name substring or exact transaction UUID",
        ),
    ] = None,
    since: Annotated[
        datetime | None, Query(description="Rows updated after this time; not a lossless cursor")
    ] = None,
    status_filter: Annotated[TransactionStatus | None, Query(alias="status")] = None,
    min_score: Annotated[int, Query(ge=0, le=100)] = 0,
    alerts_only: bool = False,
    order: Annotated[
        soc.FeedOrder,
        Query(description="recent: newest first; risk: highest model probability first"),
    ] = "recent",
) -> FeedResponse:
    """Searchable SOC window; offset pages are not a snapshot or lossless event cursor."""
    result = await soc.feed(
        session,
        limit=limit,
        offset=offset,
        q=q,
        since=since,
        status=status_filter,
        min_score=min_score,
        alerts_only=alerts_only,
        order=order,
    )
    if request.app.state.settings.api_key:
        result.stats.submission_limits = await submission_limits.summary(
            request.app.state.resources.redis
        )
    return result


@router.get("/recipients/{account_id}/flag", response_model=RecipientFlagState)
async def recipient_flag_state(
    account_id: uuid.UUID, session: SessionDep, response: Response
) -> RecipientFlagState:
    response.headers["Cache-Control"] = "no-store"
    try:
        return await recipient_flags.state(session, account_id)
    except recipient_flags.FlagError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.post(
    "/recipients/{account_id}/flag", response_model=RecipientFlagResponse | four_eyes.ApprovalOut
)
async def flag_recipient(
    account_id: uuid.UUID,
    body: RecipientFlagRequest,
    session: SessionDep,
    engine: EngineDep,
    request: Request,
    response: Response,
    officer: Annotated[str | None, Header(alias="X-SOC-Officer")] = None,
) -> RecipientFlagResponse | four_eyes.ApprovalOut:
    """Confirm a reviewed recipient; lifting a flag needs a second officer's approval."""
    response.headers["Cache-Control"] = "no-store"
    settings = request.app.state.settings
    key = settings.soc_api_key
    actor = recipient_flags.service_actor(key.get_secret_value() if key else None)
    try:
        if not body.flagged and four_eyes.Policy.of(settings).enabled:
            current = await recipient_flags.state(session, account_id)
            if current.flagged:
                proposer = four_eyes.officer(officer)
                if body.expected_version is not None and body.expected_version != current.version:
                    raise recipient_flags.FlagError(409, "flag_version_conflict")
                row = await four_eyes.propose(
                    session,
                    "lift_flag",
                    account_id,
                    {"note": body.note, "version": current.version},
                    proposer,
                )
                response.status_code = status.HTTP_202_ACCEPTED
                return four_eyes.out(row)
        return await recipient_flags.set_flag(session, engine.graph, account_id, body, actor)
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc
    except recipient_flags.FlagError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.get("/duress")
async def duress_holds(session: SessionDep) -> dict[str, list[dict[str, object]]]:
    """Silent duress holds waiting for an officer or for the automatic return."""
    rows = await session.scalars(
        select(Transaction)
        .where(Transaction.duress_state == "held")
        .order_by(Transaction.created_at)
        .limit(100)
    )
    return {
        "items": [
            {
                "transaction_id": tx.id,
                "owner_id": tx.sender_id,
                "amount": str(tx.amount),
                "held_since": tx.created_at,
                "returns_at": tx.duress_return_at,
                "priority": "urgent",
            }
            for tx in rows
        ]
    }


@router.post("/duress/{transaction_id}/return")
async def return_duress_hold(
    transaction_id: uuid.UUID,
    session: SessionDep,
    officer: Annotated[str | None, Header(alias="X-SOC-Officer")] = None,
) -> dict[str, str]:
    """Return the money now. The client's screen is not touched: the transfer simply reverses."""
    try:
        four_eyes.officer(officer)
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc
    if not await duress_hold.return_now(session, transaction_id, event="DURESS_OFFICER_RETURNED"):
        raise HTTPException(404, "duress_hold_not_found")
    return {"status": "returned"}


class OutreachClose(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["reached", "no_answer", "not_victim", "declined", "money_returned"]


def _task_out(task: OutreachTask, names: dict[uuid.UUID, str]) -> dict[str, object]:
    return {
        "id": task.id,
        "hub_id": task.hub_id,
        "client_id": task.client_id,
        "client": names.get(task.client_id, "***"),
        "via": task.via,
        "drop": names.get(task.drop_id) if task.drop_id else None,
        "payments": task.payments,
        "amount_kzt": str(task.total_kzt),
        "last_paid_at": task.last_paid_at,
        "priority": task.priority,
        "state": task.state,
        "outcome": task.outcome,
    }


@router.post("/hubs/{account_id}/outreach")
async def warn_hub_payers(account_id: uuid.UUID, session: SessionDep) -> dict[str, int]:
    """The SOC button: callback tasks and warnings for everyone who paid this hub in 72 h."""
    try:
        return await outreach.run_for_hub(session, account_id)
    except outreach.OutreachError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.get("/hubs/{account_id}/outreach/preview")
async def preview_hub_payers(
    account_id: uuid.UUID, session: SessionDep, response: Response
) -> dict[str, object]:
    """What the button would do: masked senders, amounts and drops. Creates nothing."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return await outreach.preview(session, account_id)
    except outreach.OutreachError as exc:
        raise HTTPException(exc.status, exc.code) from exc


async def _names(session: SessionDep, tasks: list[OutreachTask]) -> dict[uuid.UUID, str]:
    ids = {t.client_id for t in tasks} | {t.drop_id for t in tasks if t.drop_id}
    return await outreach.masked_names(session, ids)


@router.get("/outreach/tasks")
async def outreach_queue(
    session: SessionDep,
    state: Literal["open", "done"] = "open",
    hub_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, list[dict[str, object]]]:
    tasks = await outreach.queue(session, state=state, hub_id=hub_id, limit=limit)
    names = await _names(session, tasks)
    return {"items": [_task_out(task, names) for task in tasks]}


@router.post("/outreach/tasks/{task_id}/close")
async def close_outreach_task(
    task_id: uuid.UUID,
    body: OutreachClose,
    session: SessionDep,
    officer: Annotated[str | None, Header(alias="X-SOC-Officer")] = None,
) -> dict[str, object]:
    try:
        actor = four_eyes.officer(officer)
        task = await outreach.close_task(session, task_id, outcome=body.outcome, officer=actor)
        return _task_out(task, await _names(session, [task]))
    except four_eyes.ApprovalError as exc:
        raise HTTPException(exc.status, exc.code) from exc
    except outreach.OutreachError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.get("/recipients/{account_id}/prior-receipts", response_model=PriorReceipts)
async def prior_recipient_receipts(
    account_id: uuid.UUID,
    session: SessionDep,
    response: Response,
    version: Annotated[int, Query(ge=1)],
    days: Annotated[int, Query(ge=1, le=30)] = 7,
    cursor: uuid.UUID | None = None,
) -> PriorReceipts:
    response.headers["Cache-Control"] = "no-store"
    try:
        return await prior_receipts(session, account_id, version, days, cursor)
    except recipient_flags.FlagError as exc:
        raise HTTPException(exc.status, exc.code) from exc


@router.get("/graph/{account_id}", response_model=GraphResponse)
async def soc_graph(
    account_id: uuid.UUID,
    session: SessionDep,
    engine: EngineDep,
    depth: Annotated[int, Query(ge=1, le=3)] = 2,
) -> GraphResponse:
    """Money-flow subgraph around an account, shaped for React Flow (nodes + edges)."""
    await engine.ensure_consistent()
    try:
        graph = engine.graph
        if engine.shared_graph_reads:
            graph = GraphStore()
            # A read-only repeatable snapshot for the officer's graph, never for a debit.
            if session.get_bind().dialect.name == "postgresql":
                await session.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                )
            await hydrate_graph(
                session, graph, include_observed_devices=engine.allow_demo_overrides
            )
        return await soc.account_graph(session, graph, account_id, depth=depth)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
