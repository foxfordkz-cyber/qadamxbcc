from pathlib import Path

from sqlalchemy import text

from app.db.session import build_engine


async def synchronous_mode(url: str, *, disposable: bool) -> int:
    engine = build_engine(url, disposable=disposable)
    try:
        async with engine.connect() as connection:
            return int((await connection.execute(text("PRAGMA synchronous"))).scalar_one())
    finally:
        await engine.dispose()


async def test_disposable_sqlite_skips_fsync_and_others_keep_it(tmp_path: Path) -> None:
    # A jury room's database lives only as long as its lease: no fsync per commit.
    url = f"sqlite+aiosqlite:///{(tmp_path / 'room.db').as_posix()}"
    assert await synchronous_mode(url, disposable=True) == 0
    # Every other SQLite file keeps the default (FULL) durability.
    assert await synchronous_mode(url, disposable=False) == 2


async def test_disposable_sqlite_keeps_the_kazakh_casefold_function(tmp_path: Path) -> None:
    engine = build_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'room.db').as_posix()}", disposable=True
    )
    try:
        async with engine.connect() as connection:
            assert (
                await connection.execute(text("SELECT bcc_casefold('ҚАЗ')"))
            ).scalar_one() == "қаз"
    finally:
        await engine.dispose()
