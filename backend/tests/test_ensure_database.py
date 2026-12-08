import pytest

from scripts.ensure_database import database_name, same_server


def test_database_name_accepts_only_plain_identifiers() -> None:
    assert database_name("postgresql://u:p@db:5432/saq_bol_wallet") == "saq_bol_wallet"
    for bad in ("postgresql://u:p@db/", "postgresql://u:p@db/x;drop", 'postgresql://u:p@db/A"b'):
        with pytest.raises(ValueError, match="Database name"):
            database_name(bad)


def test_admin_url_must_be_the_same_server() -> None:
    assert same_server("postgresql://u:p@db:5432/wallet", "postgresql://u:p@db:5432/railway")
    assert not same_server("postgresql://u:p@db:5432/wallet", "postgresql://u:p@other:5432/x")
