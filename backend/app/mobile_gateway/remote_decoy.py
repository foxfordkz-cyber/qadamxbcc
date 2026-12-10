"""The client's side of the remote-control decoy: the truth, once nobody else is watching."""

from decimal import Decimal
from typing import Any

from fastapi import FastAPI

from app.api.deps import SessionDep
from app.mobile_gateway.app import IdentityDep
from app.mobile_gateway.protection import client
from app.services import remote_decoy


def install_remote_decoy(app: FastAPI) -> None:
    @app.post("/mobile/v1/protection/remote-session/ended")
    async def remote_session_ended(principal: IdentityDep, session: SessionDep) -> dict[str, Any]:
        """Called by the app when the phone stops reporting a remote session.

        Returns the transfers that were only pretended, so the app can explain them once.
        An empty list means there is nothing to tell.
        """
        rows = await remote_decoy.reveal(session, client(principal))
        return {
            "revealed": [
                {
                    "transaction_id": tx.id,
                    "amount": format(tx.amount.quantize(Decimal("0.01")), "f"),
                    "created_at": tx.created_at,
                }
                for tx in rows
            ],
            "message_kk": remote_decoy.MESSAGE_KK if rows else None,
            "message_ru": remote_decoy.MESSAGE_RU if rows else None,
        }
