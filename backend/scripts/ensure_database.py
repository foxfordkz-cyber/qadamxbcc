"""Create the service's own PostgreSQL database on a shared server when it is missing.

Railway's trial allows five services, so the persistent wallet keeps its data in a separate
database on the core API's PostgreSQL server instead of a server of its own. This runs in the
pre-deploy step before ``alembic upgrade head``: it connects through ``BCC_ADMIN_DATABASE_URL``
(the server's maintenance database) and creates the database named in ``DATABASE_URL``.
Without ``BCC_ADMIN_DATABASE_URL`` it does nothing, so other hosts are unaffected.
"""

import asyncio
import os
import re
from urllib.parse import urlparse

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from scripts.compare_row_counts import async_url

NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")


def database_name(url: str) -> str:
    name = urlparse(url).path.lstrip("/")
    if not NAME.fullmatch(name):
        raise ValueError("Database name must be lowercase letters, digits and underscores")
    return name


def same_server(target: str, admin: str) -> bool:
    a, b = urlparse(target), urlparse(admin)
    return (a.hostname, a.port) == (b.hostname, b.port)


async def ensure(target_url: str, admin_url: str) -> str:
    name = database_name(target_url)
    if not same_server(target_url, admin_url):
        raise ValueError("BCC_ADMIN_DATABASE_URL must point at the same server as DATABASE_URL")
    engine = create_async_engine(async_url(admin_url), isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            found = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
            )
            if found:
                return f"database {name} exists"
            await connection.execute(text(f'CREATE DATABASE "{name}"'))
            return f"database {name} created"
    finally:
        await engine.dispose()


def main() -> None:
    admin_url = os.environ.get("BCC_ADMIN_DATABASE_URL", "")
    if not admin_url:
        print("BCC_ADMIN_DATABASE_URL is not set; nothing to create.")
        return
    print(asyncio.run(ensure(os.environ["DATABASE_URL"], admin_url)))


if __name__ == "__main__":
    main()
