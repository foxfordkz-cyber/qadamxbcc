"""Idempotent synthetic SOC demo state, so a fresh wallet never opens on empty screens.

Every row has a stable uuid5 id derived from a fixed key; a second run finds the rows and
adds nothing. Only rows owned by this module are written: existing accounts, balances and
transactions (e.g. the live demo client used in the Honor chain) are never read or changed.

The cases are capped below the live-chain model score on purpose, so a fresh 900 000 KZT
transfer during a call always ranks above them in the ML-ranked queue.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.kz import make_kz_iban
from app.db.base import utcnow
from app.models import Account, EdgeType, GraphEdge, RiskEvent, Transaction, TransactionStatus
from app.models.governance import APPROVED, SocApproval
from app.services import audit_chain

NAMESPACE = uuid.UUID("5a9b0c1e-5a9b-4b0c-8e1d-0d3a1d0e5eed")
DEMO_PROPOSER = "officer:demo.proposer"
DEMO_APPROVER = "officer:demo.approver"
# Highest seeded ML score; the live chain scores above this (see tests).
MAX_SEEDED_ML_SCORE = 78.0


def sid(key: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, key)


@dataclass(frozen=True)
class _Person:
    key: str
    name: str
    n: int


VICTIMS = (
    _Person("victim-aigerim", "Демо-клиент Айгерим Т.", 1),
    _Person("victim-marat", "Демо-клиент Марат С.", 2),
    _Person("victim-dinara", "Демо-клиент Динара К.", 3),
    _Person("victim-yerlan", "Демо-клиент Ерлан Б.", 4),
    _Person("victim-saule", "Демо-клиент Сәуле Н.", 5),
)
HUB = _Person("drop-hub", "Демо-дроп (узел сети)", 20)
DROPS = tuple(_Person(f"drop-{i}", f"Демо-дроп №{i}", 20 + i) for i in range(1, 9))


@dataclass(frozen=True)
class _Case:
    key: str
    scheme: str
    title_ru: str
    title_kk: str
    sender: _Person
    recipient: _Person
    amount: str
    ml_score: float
    risk_score: int
    hours_ago: int
    active_call: bool
    rule: str
    reason_ru: str
    reason_kk: str
    decided: bool = False


CASES = (
    _Case(
        "case-bank-call",
        "fake_bank_security_call",
        "Звонок «службы безопасности банка»",
        "«Банк қауіпсіздік қызметі» қоңырауы",
        VICTIMS[0],
        DROPS[0],
        "850000",
        78.0,
        96,
        2,
        True,
        "ACTIVE_CALL_LARGE_TRANSFER",
        "Крупный перевод новому получателю во время звонка.",
        "Қоңырау кезінде жаңа алушыға ірі аударым.",
    ),
    _Case(
        "case-investment",
        "investment_scam",
        "«Инвестиционная платформа»",
        "«Инвестициялық платформа»",
        VICTIMS[1],
        DROPS[1],
        "620000",
        76.5,
        94,
        3,
        False,
        "NEW_RECIPIENT_FROM_DEPOSIT",
        "Снятие депозита и перевод новому получателю в один день.",
        "Депозитті алып, сол күні жаңа алушыға аудару.",
    ),
    _Case(
        "case-drop-account",
        "drop_account",
        "Счёт-дроп: входящие от 6 клиентов за сутки",
        "Дроп шоты: тәулігіне 6 клиенттен түсім",
        VICTIMS[2],
        HUB,
        "240000",
        71.0,
        83,
        5,
        False,
        "HUB_FAN_IN",
        "Получатель принял переводы от многих клиентов за сутки.",
        "Алушы бір тәулікте көп клиенттен аударым қабылдады.",
    ),
    _Case(
        "case-family",
        "family_emergency",
        "«Родственник попал в беду»",
        "«Туысым қиналды»",
        VICTIMS[3],
        DROPS[2],
        "300000",
        64.0,
        78,
        7,
        True,
        "ACTIVE_CALL_NEW_RECIPIENT",
        "Срочный перевод новому получателю во время звонка.",
        "Қоңырау кезінде жаңа алушыға шұғыл аударым.",
    ),
    _Case(
        "case-bank-call-2",
        "fake_bank_security_call",
        "Звонок «сотрудника банка»: перевод на «безопасный счёт»",
        "«Банк қызметкері» қоңырауы: «қауіпсіз шотқа» аудару",
        VICTIMS[4],
        DROPS[3],
        "410000",
        58.0,
        72,
        9,
        True,
        "ACTIVE_CALL_LARGE_TRANSFER",
        "Перевод на «безопасный счёт» во время звонка.",
        "Қоңырау кезінде «қауіпсіз шотқа» аударым.",
    ),
    _Case(
        "case-investment-2",
        "investment_scam",
        "«Гарантированная доходность»",
        "«Кепілді табыс»",
        VICTIMS[0],
        DROPS[4],
        "150000",
        49.0,
        64,
        12,
        False,
        "NEW_RECIPIENT_ATYPICAL_AMOUNT",
        "Сумма втрое выше обычной для клиента, получатель новый.",
        "Сома клиент үшін әдеттегіден үш есе жоғары, алушы жаңа.",
    ),
    _Case(
        "case-drop-account-2",
        "drop_account",
        "Счёт-дроп: быстрый транзит",
        "Дроп шоты: жылдам транзит",
        VICTIMS[1],
        DROPS[5],
        "95000",
        41.0,
        58,
        20,
        False,
        "RAPID_PASS_THROUGH",
        "Деньги уходят со счёта получателя в течение минут.",
        "Ақша алушының шотынан бірнеше минутта кетеді.",
    ),
    _Case(
        "case-family-decided",
        "family_emergency",
        "«Родственник попал в беду» — решено, получатель в стоп-листе",
        "«Туысым қиналды» — шешілді, алушы стоп-тізімде",
        VICTIMS[2],
        DROPS[6],
        "180000",
        55.0,
        70,
        30,
        True,
        "ACTIVE_CALL_NEW_RECIPIENT",
        "Срочный перевод новому получателю во время звонка.",
        "Қоңырау кезінде жаңа алушыға шұғыл аударым.",
        decided=True,
    ),
)


def _account(person: _Person, now: datetime) -> Account:
    return Account(
        id=sid(f"account:{person.key}"),
        iin=f"99{person.n:010d}",
        iban=make_kz_iban(f"{900_000_000_000 + person.n:013d}"),
        phone=f"+77099{person.n:06d}",
        full_name=person.name,
        device_id=f"demo-soc-device-{person.n}",
        avg_tx_amount=Decimal("45000"),
        is_flagged=person in DROPS or person is HUB,
        has_network_history=person in DROPS or person is HUB,
        created_at=now - timedelta(days=40),
    )


def _transaction(case: _Case, now: datetime) -> Transaction:
    at = now - timedelta(hours=case.hours_ago)
    status = TransactionStatus.CANCELLED if case.decided else TransactionStatus.BLOCKED
    tx = Transaction(
        id=sid(f"tx:{case.key}"),
        sender_id=sid(f"account:{case.sender.key}"),
        recipient_id=sid(f"account:{case.recipient.key}"),
        amount=Decimal(case.amount),
        status=status,
        risk_score=case.risk_score,
        device_id=f"demo-soc-device-{case.sender.n}",
        active_call=case.active_call,
        is_new_recipient=True,
        resolution_action="cancel" if case.decided else None,
        resolved_at=at + timedelta(minutes=12) if case.decided else None,
        # Strictly validated when read back: only real schema fields belong in the snapshots.
        evaluation_snapshot={"ml_score": case.ml_score},
        created_at=at,
        updated_at=at,
    )
    tx.risk_events = [
        RiskEvent(
            id=sid(f"risk:{case.key}"),
            layer="rules",
            rule_code=case.rule,
            score_delta=case.risk_score,
            reason_kk=case.reason_kk,
            reason_ru=case.reason_ru,
            evidence={
                "synthetic": True,
                "scheme": case.scheme,
                "title_ru": case.title_ru,
                "title_kk": case.title_kk,
            },
            created_at=at,
        )
    ]
    return tx


def _edges(now: datetime) -> list[GraphEdge]:
    hub = sid(f"account:{HUB.key}")
    rows = [
        GraphEdge(
            id=sid(f"edge:{HUB.key}>{drop.key}"),
            source_id=hub,
            target_id=sid(f"account:{drop.key}"),
            edge_type=EdgeType.TRANSFER,
            weight=float(120_000 + 35_000 * drop.n),
            tx_count=2 + drop.n % 4,
            last_seen_at=now - timedelta(hours=drop.n),
        )
        for drop in DROPS
    ]
    rows.extend(
        GraphEdge(
            id=sid(f"edge:{victim.key}>{HUB.key}"),
            source_id=sid(f"account:{victim.key}"),
            target_id=hub,
            edge_type=EdgeType.TRANSFER,
            weight=float(90_000 + 20_000 * victim.n),
            tx_count=1,
            last_seen_at=now - timedelta(hours=victim.n),
        )
        for victim in VICTIMS
    )
    rows.append(
        GraphEdge(
            id=sid("edge:shared-device:drop-1:drop-2"),
            source_id=sid(f"account:{DROPS[0].key}"),
            target_id=sid(f"account:{DROPS[1].key}"),
            edge_type=EdgeType.SHARED_DEVICE,
            weight=0.0,
            tx_count=0,
            last_seen_at=now,
        )
    )
    return rows


@dataclass
class SocDemoReport:
    accounts: int = 0
    cases: int = 0
    edges: int = 0
    approvals: int = 0


async def seed_soc_demo(
    factory: async_sessionmaker[AsyncSession], *, now: datetime | None = None
) -> SocDemoReport:
    """Insert whatever is missing; return how many rows this call actually added."""
    now = now or utcnow()
    report = SocDemoReport()
    async with factory() as session:
        for person in (*VICTIMS, HUB, *DROPS):
            if await session.get(Account, sid(f"account:{person.key}")) is None:
                session.add(_account(person, now))
                report.accounts += 1
        await session.flush()
        for case in CASES:
            if await session.get(Transaction, sid(f"tx:{case.key}")) is None:
                session.add(_transaction(case, now))
                report.cases += 1
        for edge in _edges(now):
            if await session.get(GraphEdge, edge.id) is None:
                session.add(edge)
                report.edges += 1
        await session.flush()
        report.approvals = await _four_eyes_case(session, now)
        await session.commit()
    return report


async def _four_eyes_case(session: AsyncSession, now: datetime) -> int:
    """One decided case: stop-list entry proposed by one officer, approved by another."""
    approval_id = sid("approval:case-family-decided")
    if await session.get(SocApproval, approval_id) is not None:
        return 0
    subject = sid(f"account:{DROPS[6].key}")
    proposed_at = now - timedelta(hours=30) + timedelta(minutes=14)
    decided_at = proposed_at + timedelta(minutes=6)
    session.add(
        SocApproval(
            id=approval_id,
            kind="stoplist_add",
            subject_id=subject,
            payload={"synthetic": True, "case": "case-family-decided"},
            state=APPROVED,
            proposed_by=DEMO_PROPOSER,
            proposed_at=proposed_at,
            decided_by=DEMO_APPROVER,
            decided_at=decided_at,
            decision_note="Синтетическое демо: подтверждено вторым сотрудником.",
        )
    )
    for event, actor in (("PROPOSED", DEMO_PROPOSER), ("APPROVED", DEMO_APPROVER)):
        await audit_chain.append(
            session,
            "soc_approval",
            approval_id,
            {
                "event": event,
                "kind": "stoplist_add",
                "subject_id": str(subject),
                "actor": actor,
                "synthetic": True,
            },
        )
    return 1
