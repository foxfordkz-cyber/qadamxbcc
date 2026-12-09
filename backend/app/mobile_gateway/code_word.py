"""Reminder settings for the family code word. The word itself is never sent to us."""

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import SessionDep
from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.models import FamilyCodeWord
from app.mobile_gateway.app import IdentityDep
from app.mobile_gateway.protection import client


class CodeWordHint(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    hint: str = Field(min_length=3, max_length=80)


def install_code_word(app: FastAPI) -> None:
    path = "/mobile/v1/protection/code-word"

    @app.get(path)
    async def read(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        row = await session.get(FamilyCodeWord, client(principal))
        return {"enabled": row is not None, "hint": row.hint if row else None}

    @app.put(path)
    async def save(
        body: CodeWordHint, principal: IdentityDep, session: SessionDep
    ) -> dict[str, Any]:
        owner = client(principal)
        row = await session.get(FamilyCodeWord, owner)
        if row is None:
            session.add(FamilyCodeWord(owner_id=owner, hint=body.hint))
        else:
            row.hint, row.updated_at = body.hint, utcnow()
        record(session, owner, owner, owner, "FAMILY_CODE_WORD_SET")
        await session.commit()
        return {"enabled": True, "hint": body.hint}

    @app.delete(path)
    async def remove(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        owner = client(principal)
        row = await session.get(FamilyCodeWord, owner)
        if row is not None:
            await session.delete(row)
            record(session, owner, owner, owner, "FAMILY_CODE_WORD_REMOVED")
            await session.commit()
        return {"enabled": False, "hint": None}
