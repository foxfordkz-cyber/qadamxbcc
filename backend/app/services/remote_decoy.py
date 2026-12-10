"""Remote-control decoy.

When the phone reports a live remote-control session (RustDesk, AnyDesk, TeamViewer, a
mirrored screen) and the client sends money to someone they have never paid, the person
watching the screen is shown an ordinary "Transfer sent" receipt. Nothing is paid: the
transfer is recorded as blocked, the payee is proposed for the shared stop-list, and a SOC
case opens. Once the remote session is over, the client (and only then) is told calmly
what happened. Built on the duress-PIN silent path (``app.services.duress``).

Unlike a duress hold the balance is not shown debited: no money left, so nothing has to
come back later.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import replace
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.integrations.audit import record
from app.integrations.cases.hold_case import open_hold_case
from app.models import RiskEvent, Transaction, TransactionStatus
from app.services import explain, stoplist
from app.services.antifraud import LAYER_BEHAVIORAL, Evaluation, RiskReason, TransferContext

STATE = "decoy"
REVEALED = "revealed"
CODE = "REMOTE_CONTROL_DECOY"
SOURCE = "remote_decoy"

MESSAGE_KK = (
    "Телефоныңызды басқа біреу басқарып тұрды. Шотыңыздан ақша шыққан жоқ. "
    "Қашықтан басқару қолданбасын жойыңыз және ешкімге кодтарыңызды айтпаңыз."
)
MESSAGE_RU = (
    "Кто-то управлял вашим телефоном. Деньги с вашего счёта не ушли. "
    "Удалите программу удалённого доступа и никому не сообщайте коды."
)


def masked(tx: Transaction) -> bool:
    return tx.duress_state == STATE


def applies(ctx: TransferContext, is_new_recipient: bool, *, duress_pin: bool) -> bool:
    """A live remote session plus a first payment to this payee. The duress PIN wins."""
    return ctx.screen_share_active and is_new_recipient and not duress_pin


def block(evaluation: Evaluation) -> Evaluation:
    kk, ru = explain.render(CODE)
    reason = RiskReason(CODE, LAYER_BEHAVIORAL, 100, kk, ru, {"session": "active"})
    hk, hr = explain.HEADLINES[TransactionStatus.BLOCKED]
    return replace(
        evaluation,
        decision=TransactionStatus.BLOCKED,
        score=100,
        reasons=[*evaluation.reasons, reason],
        headline_kk=hk,
        headline_ru=hr,
        cooling_off_minutes=0,
    )


async def open_incident(session: AsyncSession, tx_id: uuid.UUID) -> None:
    """Idempotent: one SOC case per transfer and one stop-list proposal per payee."""
    tx = await session.get(Transaction, tx_id)
    if tx is None or tx.duress_state not in (STATE, REVEALED):
        return
    await open_hold_case(session, tx, trigger="remote_decoy")
    await stoplist.feed(session, tx.recipient_id, SOURCE, f"tx:{tx.id}")
    await session.commit()


async def open_incident_quietly(session: AsyncSession, tx_id: uuid.UUID) -> None:
    try:
        await open_incident(session, tx_id)
    except Exception:  # isolation boundary: the decoy receipt must stay normal
        await session.rollback()
        logging.getLogger(__name__).warning("Remote decoy incident deferred")


async def reveal(
    session: AsyncSession, owner: uuid.UUID, now: datetime | None = None
) -> list[Transaction]:
    """The remote session is over: unmask every decoy of this client. Idempotent."""
    now = now or utcnow()
    rows = list(
        await session.scalars(
            select(Transaction)
            .where(Transaction.sender_id == owner, Transaction.duress_state == STATE)
            .order_by(Transaction.created_at)
            .with_for_update()
        )
    )
    for tx in rows:
        await session.refresh(tx, ["risk_events"])
        tx.duress_state = REVEALED
        tx.risk_events.append(
            RiskEvent(
                layer=LAYER_BEHAVIORAL,
                rule_code="REMOTE_DECOY_REVEALED",
                score_delta=0,
                reason_kk="Қашықтан басқару аяқталды: клиентке шындық айтылды.",
                reason_ru="Удалённое управление закончилось: клиенту сказали правду.",
                evidence={"event": "REMOTE_DECOY_REVEALED"},
                created_at=now,
            )
        )
        record(session, tx.sender_id, tx.id, tx.id, "REMOTE_DECOY_REVEALED")
    if rows:
        await session.commit()
    for tx in rows:
        # A case that failed to open at transfer time is opened now.
        await open_incident_quietly(session, tx.id)
    return rows
