"""Site assistant endpoints. Only the site's server calls them, with the transfer key."""

import itertools
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.assistant import (
    AssistantBudgetError,
    AssistantRateLimitError,
    AssistantService,
    AssistantUnavailableError,
    Turn,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1200)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lang: Literal["kk", "ru"]
    messages: list[ChatTurn] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def alternating(self) -> "ChatRequest":
        roles = [turn.role for turn in self.messages]
        if roles[0] != "user" or roles[-1] != "user":
            raise ValueError("The conversation must start and end with the visitor")
        if any(a == b for a, b in itertools.pairwise(roles)):
            raise ValueError("Turns must alternate")
        if sum(len(turn.content) for turn in self.messages) > 6000:
            raise ValueError("Conversation is too long")
        return self


class ChatReply(BaseModel):
    reply: str


class AssistantStatus(BaseModel):
    enabled: bool
    model: str


def _service(request: Request) -> AssistantService:
    service: AssistantService = request.app.state.assistant
    return service


@router.get("/status", response_model=AssistantStatus)
async def status(request: Request) -> AssistantStatus:
    service = _service(request)
    return AssistantStatus(enabled=service.enabled, model=service.model)


@router.post("/chat", response_model=ChatReply)
async def chat(
    body: ChatRequest,
    request: Request,
    visitor: Annotated[str | None, Header(alias="X-Saq-Visitor", max_length=128)] = None,
) -> ChatReply | JSONResponse:
    service = _service(request)
    client = request.client.host if request.client else "unknown"
    turns = [Turn(role=turn.role, text=turn.content) for turn in body.messages]
    try:
        reply = await service.reply(body.lang, turns, visitor or client)
    except AssistantRateLimitError as exc:
        return JSONResponse(
            {"detail": "assistantRateLimited"},
            429,
            headers={"Retry-After": str(exc.retry_after), "Cache-Control": "no-store"},
        )
    except AssistantBudgetError as exc:
        raise HTTPException(503, "assistantBudgetReached") from exc
    except AssistantUnavailableError as exc:
        raise HTTPException(503, "assistantUnavailable") from exc
    return ChatReply(reply=reply)
