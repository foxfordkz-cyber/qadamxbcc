"""The synthetic SOC demo state is complete, idempotent and never outranks a live case."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Account, GraphEdge, Transaction
from app.models.governance import AuditChain, SocApproval
from app.services import audit_chain
from app.services.soc_demo import MAX_SEEDED_ML_SCORE, seed_soc_demo
from tests.test_api import API, DAY, World
from tests.test_api import world as world


async def counts(factory: async_sessionmaker[AsyncSession]) -> tuple[int, int, int, int, int]:
    async with factory() as session:
        return (
            await session.scalar(select(func.count()).select_from(Account)) or 0,
            await session.scalar(select(func.count()).select_from(Transaction)) or 0,
            await session.scalar(select(func.count()).select_from(GraphEdge)) or 0,
            await session.scalar(select(func.count()).select_from(SocApproval)) or 0,
            await session.scalar(select(func.count()).select_from(AuditChain)) or 0,
        )


async def test_seed_is_complete_and_idempotent(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    first = await seed_soc_demo(session_factory)
    assert 6 <= first.cases <= 10
    assert first.approvals == 1
    after_first = await counts(session_factory)

    second = await seed_soc_demo(session_factory)
    third = await seed_soc_demo(session_factory)
    assert (second.accounts, second.cases, second.edges, second.approvals) == (0, 0, 0, 0)
    assert (third.accounts, third.cases, third.edges, third.approvals) == (0, 0, 0, 0)
    assert await counts(session_factory) == after_first  # restart/re-run adds nothing

    async with session_factory() as session:
        high = (
            await session.scalars(
                select(Transaction).where(
                    Transaction.risk_score >= 90, Transaction.resolved_at.is_(None)
                )
            )
        ).all()
        assert len(high) >= 2  # open high-risk cases
        decided = (
            await session.scalars(select(Transaction).where(Transaction.resolved_at.is_not(None)))
        ).all()
        assert len(decided) == 1
        approval = await session.scalar(select(SocApproval))
        assert approval is not None
        assert approval.state == "approved"
        assert approval.proposed_by != approval.decided_by
        linked = await session.scalar(select(func.count()).select_from(GraphEdge))
        assert (linked or 0) >= 8
        assert (await audit_chain.verify(session)).ok  # journal chain is intact
        assert all(t.evaluation_snapshot["ml_score"] <= MAX_SEEDED_ML_SCORE for t in high)


async def test_new_live_case_ranks_above_seeded_cases(world: World) -> None:
    await seed_soc_demo(world.sessions)
    live = await world.evaluate(
        "victim",
        "scammer",
        900_000,
        context={"active_call": True, "from_deposit": True},
        occurred_at=DAY.isoformat(),
    )
    queue = (await world.client.get(f"{API}/soc/feed", params={"order": "risk"})).json()
    items = queue["items"]
    assert items[0]["transaction_id"] == live["transaction_id"]
    assert sum(1 for row in items if row["transaction_id"] == live["transaction_id"]) == 1
    assert len(items) >= 9  # one live case plus the seeded queue
