"""Compare exact row counts of every public table between two PostgreSQL databases.

Used after ``pg_restore`` when the backend moves from Render to Railway. Both addresses come
from the environment only (``SOURCE_DATABASE_URL`` and ``TARGET_DATABASE_URL``), so no
password lands in shell history or in the process list. Exits non-zero on any difference.
"""

import asyncio
import os
import sys
from collections.abc import Mapping

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

TABLES_SQL = """
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY table_name
"""


def async_url(url: str) -> str:
    """Accept the Render, Railway and SQLAlchemy spellings; return the asyncpg driver URL."""
    for prefix in ("postgresql+asyncpg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix) :]
    raise ValueError("Expected a postgresql:// address")


def compare(source: Mapping[str, int], target: Mapping[str, int]) -> list[str]:
    """Human-readable lines for every table whose presence or count differs."""
    problems: list[str] = []
    for table in sorted(source.keys() | target.keys()):
        if table not in target:
            problems.append(f"{table}: missing in target (source {source[table]})")
        elif table not in source:
            problems.append(f"{table}: only in target ({target[table]})")
        elif source[table] != target[table]:
            problems.append(f"{table}: source {source[table]} != target {target[table]}")
    return problems


async def count_rows(url: str) -> dict[str, int]:
    engine = create_async_engine(async_url(url), pool_size=1)
    try:
        async with engine.connect() as connection:
            tables = list((await connection.execute(text(TABLES_SQL))).scalars())
            counts: dict[str, int] = {}
            for table in tables:
                quoted = '"' + str(table).replace('"', '""') + '"'
                query = text(f"SELECT count(*) FROM public.{quoted}")
                counts[str(table)] = int((await connection.execute(query)).scalar_one())
            return counts
    finally:
        await engine.dispose()


async def main() -> int:
    source_url = os.environ.get("SOURCE_DATABASE_URL", "")
    target_url = os.environ.get("TARGET_DATABASE_URL", "")
    if not source_url or not target_url:
        print("Set SOURCE_DATABASE_URL and TARGET_DATABASE_URL.", file=sys.stderr)
        return 2
    source, target = await asyncio.gather(count_rows(source_url), count_rows(target_url))
    for table in sorted(source):
        print(f"{table:48} {source[table]:>10} {target.get(table, '-')!s:>10}")
    problems = compare(source, target)
    for line in problems:
        print("MISMATCH " + line, file=sys.stderr)
    rows = sum(source.values())
    print(f"{len(source)} tables, {rows} rows in source; {len(problems)} differences")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
