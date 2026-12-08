import pytest

from scripts.compare_row_counts import async_url, compare


def test_async_url_accepts_render_and_sqlalchemy_spellings() -> None:
    assert async_url("postgres://u:p@h:5432/db") == "postgresql+asyncpg://u:p@h:5432/db"
    assert async_url("postgresql+asyncpg://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    assert async_url("postgresql://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    with pytest.raises(ValueError, match="postgresql"):
        async_url("mysql://u:p@h/db")


def test_compare_reports_missing_extra_and_different_tables() -> None:
    source = {"accounts": 10, "transfers": 42, "audit": 3}
    target = {"accounts": 10, "transfers": 41, "extra": 1}
    assert compare(source, target) == [
        "audit: missing in target (source 3)",
        "extra: only in target (1)",
        "transfers: source 42 != target 41",
    ]
    assert compare(source, dict(source)) == []
