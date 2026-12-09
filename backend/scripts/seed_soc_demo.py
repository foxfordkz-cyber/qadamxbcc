"""Seed the synthetic SOC demo state; safe to run on every start (idempotent).

Enabled only with BCC_SOC_DEMO_SEED=true in a local/demo/test environment.
"""

import asyncio
import os

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.services.soc_demo import seed_soc_demo

ADVISORY_LOCK = 734910242


async def main() -> None:
    if os.environ.get("BCC_SOC_DEMO_SEED", "false").lower() != "true":
        return
    settings = get_settings()
    if settings.environment not in {"local", "demo", "test"}:
        raise RuntimeError("SOC demo seed is forbidden outside local/demo/test environments")
    engine = build_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            postgres = connection.dialect.name == "postgresql"
            if postgres:
                await connection.execute(text(f"SELECT pg_advisory_lock({ADVISORY_LOCK})"))
            try:
                report = await seed_soc_demo(build_session_factory(engine))
                print(
                    f"SOC demo seed: +{report.accounts} accounts, +{report.cases} cases, "
                    f"+{report.edges} edges, +{report.approvals} approvals",
                    flush=True,
                )
            finally:
                if postgres:
                    await connection.execute(text(f"SELECT pg_advisory_unlock({ADVISORY_LOCK})"))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
