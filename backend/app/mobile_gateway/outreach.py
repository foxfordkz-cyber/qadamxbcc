"""Warnings shown to a client who paid a recipient that SOC later blocked."""

from typing import Any

from fastapi import FastAPI

from app.api.deps import SessionDep
from app.mobile_gateway.app import IdentityDep
from app.mobile_gateway.protection import client
from app.services import outreach


def install_outreach(app: FastAPI) -> None:
    @app.get("/mobile/v1/protection/warnings")
    async def warnings(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        """Kazakh and Russian text, the amount and the number to call. Own warnings only."""
        return {"items": await outreach.warnings_for(session, client(principal))}
