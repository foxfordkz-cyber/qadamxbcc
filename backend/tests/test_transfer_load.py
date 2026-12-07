import pytest

from scripts.load.transfer_load import check_accounts, local_bank, plan_requests, run


def test_a_plan_beyond_the_per_sender_daily_cap_is_refused() -> None:
    accounts = [{"id": str(n), "phone": f"+7701{n:07d}"} for n in range(10)]
    total = plan_requests([50, 100, 200], 120)
    assert total == 42_000
    with pytest.raises(ValueError, match="at least 84 senders"):
        check_accounts(accounts, total)
    with pytest.raises(ValueError, match="must be positive"):
        plan_requests([0], 10)


async def test_a_short_local_stage_answers_every_request() -> None:
    async with local_bank(48) as (client, accounts):
        [stage] = await run(client, accounts, [20], 1, pause=0)

    assert stage["requests"] == 20
    assert stage["error_rate"] == 0
    assert stage["successful_requests"]["samples"] == 20
    assert sum(stage["status_mix"].values()) == 20
    assert stage["p95_ms"] is not None
