"""Open-loop load test of POST /api/v1/transfers/evaluate at fixed request rates.

Each stage sends requests on a fixed schedule (``rate`` per second for ``seconds``),
whether or not earlier ones have answered, so a slow server shows up as latency and errors
instead of a quietly lower send rate. Traffic: 80 % ordinary transfers between rotating
seeded accounts, 10 % a social-engineering transfer during a call, 10 % a drop-hub payment.

Remote run against a DISPOSABLE environment (every request is persisted; never the live
demo database). The key is read from the environment only, never from the command line:

    BCC_API_KEY=... uv run python -m scripts.load.transfer_load \\
        --base-url https://<load-env>.up.railway.app --accounts accounts.json \\
        --rates 50,100,200 --seconds 120 --out load.json

``accounts.json`` is a list of {"id", "phone"} of seeded synthetic accounts; write it with
``BCC_DATABASE_URL=... uv run python -m scripts.load.transfer_load --dump-accounts
accounts.json`` against the same disposable database. The server
keeps at most 512 scored rows per sender per 24 h, so the script refuses a plan that would
send more than 500 requests from one sender.

Local in-process run (SQLite file + in-memory Redis, one process; a smoke test of the
script and of per-request cost on this machine, not a production number):

    uv run python -m scripts.load.transfer_load --local 120 --rates 20,40 --seconds 10
"""

import argparse
import asyncio
import json
import math
import os
import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import httpx

from scripts.benchmark_http import _payload, _summary

PATH = "/api/v1/transfers/evaluate"
PER_SENDER_LIMIT = 500
STATUSES = {"approved", "cooling_off", "blocked"}


def plan_requests(rates: list[int], seconds: int) -> int:
    if not rates or any(rate < 1 for rate in rates) or seconds < 1:
        raise ValueError("rates and seconds must be positive")
    return sum(rate * seconds for rate in rates)


def check_accounts(accounts: list[dict[str, str]], total: int) -> None:
    if len(accounts) < 2 or len({a["id"] for a in accounts}) != len(accounts):
        raise ValueError("accounts must contain at least two distinct IDs")
    needed = math.ceil(total / PER_SENDER_LIMIT)
    if len(accounts) < needed:
        raise ValueError(
            f"{total} requests need at least {needed} senders "
            f"({PER_SENDER_LIMIT} per sender per day); got {len(accounts)}"
        )


async def stage(
    client: httpx.AsyncClient,
    rate: int,
    seconds: int,
    offset: int,
    accounts: list[dict[str, str]],
    max_in_flight: int,
) -> dict[str, Any]:
    latencies: list[float] = []
    successes: list[float] = []
    statuses: Counter[str] = Counter()
    errors: Counter[str] = Counter()
    in_flight = 0
    peak = 0

    async def one(i: int) -> None:
        nonlocal in_flight
        name, body = _payload(i, accounts)
        payload = {"request_id": str(uuid.uuid4()), **body}
        started = time.perf_counter()
        failure: str | None = None
        status = ""
        try:
            reply = await client.post(PATH, json=payload)
            if reply.status_code != 200:
                failure = f"http_{reply.status_code}"
            else:
                status = str(reply.json().get("status"))
                if status not in STATUSES:
                    failure = "invalid_response"
        except httpx.HTTPError as exc:
            failure = f"transport_{type(exc).__name__}"
        except ValueError:
            failure = "invalid_response"
        finally:
            in_flight -= 1
        elapsed = (time.perf_counter() - started) * 1000
        latencies.append(elapsed)
        if failure:
            errors[failure] += 1
        else:
            successes.append(elapsed)
            statuses[f"{name}:{status}"] += 1

    total = rate * seconds
    tasks: list[asyncio.Task[None]] = []
    start = time.perf_counter()
    for n in range(total):
        delay = start + n / rate - time.perf_counter()
        if delay > 0:
            await asyncio.sleep(delay)
        if in_flight >= max_in_flight:
            # The generator never hides a slow server by waiting: an overflow is an error.
            errors["client_in_flight_limit"] += 1
            continue
        in_flight += 1
        peak = max(peak, in_flight)
        tasks.append(asyncio.create_task(one(offset + n)))
    sent_seconds = time.perf_counter() - start
    await asyncio.gather(*tasks)
    failed = sum(errors.values())
    return {
        "target_rps": rate,
        "seconds": seconds,
        "requests": total,
        "send_rate_rps": round(total / sent_seconds, 1),
        "completed_rps": round(len(successes) / (time.perf_counter() - start), 1),
        **_summary(latencies),
        "successful_requests": _summary(successes),
        "error_rate": round(failed / total, 5),
        "errors": dict(errors),
        "peak_in_flight": peak,
        "status_mix": dict(sorted(statuses.items())),
    }


async def run(
    client: httpx.AsyncClient,
    accounts: list[dict[str, str]],
    rates: list[int],
    seconds: int,
    *,
    max_in_flight: int = 2000,
    pause: float = 5,
) -> list[dict[str, Any]]:
    check_accounts(accounts, plan_requests(rates, seconds))
    results = []
    offset = 0
    for index, rate in enumerate(rates):
        if index:
            await asyncio.sleep(pause)
        results.append(await stage(client, rate, seconds, offset, accounts, max_in_flight))
        offset += rate * seconds
    return results


@asynccontextmanager
async def local_bank(
    accounts: int,
) -> AsyncIterator[tuple[httpx.AsyncClient, list[dict[str, str]]]]:
    """A seeded in-process API on a temporary SQLite file and an in-memory Redis."""
    import fakeredis
    from sqlalchemy import select

    from app.core.config import Settings
    from app.core.resources import Resources
    from app.db.base import Base
    from app.db.session import build_engine, build_session_factory
    from app.main import create_app
    from app.models import Account
    from scripts.seed_bcc import seed

    with TemporaryDirectory(prefix="saq-load-") as folder:
        url = "sqlite+aiosqlite:///" + (Path(folder) / "load.db").as_posix()
        engine = build_engine(url)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            sessions = build_session_factory(engine)
            redis = fakeredis.FakeAsyncRedis()
            await seed(sessions, redis, n_background_accounts=accounts, n_background_transactions=0)
            async with sessions() as session:
                rows = (await session.execute(select(Account.id, Account.phone))).all()
            # The per-address limiter would answer 429 to one generator; lift it here.
            settings = Settings(database_url=url, request_rate_limit_per_minute=60_000)
            app = create_app(
                settings, Resources.build(settings, session_factory=sessions, redis=redis)
            )
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://load", timeout=30
                ) as client,
            ):
                yield client, [{"id": str(i), "phone": p} for i, p in rows]
            await redis.aclose()
        finally:
            await engine.dispose()


async def dump_accounts() -> list[dict[str, str]]:
    """Synthetic senders of the disposable load database named by ``BCC_DATABASE_URL``."""
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.db.session import build_engine
    from app.models import Account

    settings = get_settings()
    if settings.environment == "pilot":
        raise SystemExit("Refusing to read accounts from a pilot database")
    engine = build_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            rows = (await connection.execute(select(Account.id, Account.phone))).all()
    finally:
        await engine.dispose()
    return [{"id": str(account), "phone": phone} for account, phone in rows]


async def main_async(
    args: argparse.Namespace, remote_accounts: list[dict[str, str]]
) -> dict[str, Any]:
    rates = [int(rate) for rate in args.rates.split(",")]
    if args.local:
        async with local_bank(args.local) as (client, accounts):
            stages = await run(client, accounts, rates, args.seconds, pause=args.pause)
        target = f"local in-process, SQLite + in-memory Redis, {args.local} seeded accounts"
    else:
        accounts = remote_accounts
        key = os.environ.get("BCC_API_KEY")
        headers = {"X-BCC-API-Key": key} if key else {}
        limits = httpx.Limits(
            max_connections=args.connections, max_keepalive_connections=args.connections
        )
        async with httpx.AsyncClient(
            base_url=args.base_url, headers=headers, timeout=15, limits=limits
        ) as client:
            stages = await run(client, accounts, rates, args.seconds, pause=args.pause)
        target = args.base_url
    return {
        "generated_by": "backend/scripts/load/transfer_load.py",
        "target": target,
        "load_model": "open loop; fixed send schedule per stage; latency is client-observed",
        "traffic": "80% ordinary, 10% call scam preset, 10% drop-hub preset",
        "stages": stages,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--accounts", help="JSON list of {id, phone} seeded synthetic accounts")
    parser.add_argument("--local", type=int, default=0, help="seed N accounts in-process")
    parser.add_argument("--rates", default="50,100,200")
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--pause", type=float, default=5)
    parser.add_argument("--connections", type=int, default=400)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--dump-accounts",
        type=Path,
        help="write {id, phone} of the BCC_DATABASE_URL database to this file and exit",
    )
    args = parser.parse_args()
    if args.dump_accounts:
        dumped = asyncio.run(dump_accounts())
        args.dump_accounts.write_text(json.dumps(dumped, indent=1) + "\n", encoding="utf-8")
        print(len(dumped), "accounts")
        return
    accounts: list[dict[str, str]] = []
    if not args.local:
        if not args.accounts:
            raise SystemExit("--accounts is required for a remote run")
        accounts = json.loads(Path(args.accounts).read_text(encoding="utf-8"))
    report = asyncio.run(main_async(args, accounts))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    for row in report["stages"]:
        print(
            row["target_rps"],
            "rps: p50",
            row["p50_ms"],
            "p95",
            row["p95_ms"],
            "p99",
            row["p99_ms"],
            "errors",
            row["error_rate"],
        )


if __name__ == "__main__":
    main()
