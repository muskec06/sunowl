import asyncio
import os
import time
import uuid
from collections.abc import Iterator

import asyncpg
import pytest

ADMIN_DSN = os.environ.get("SUNOWL_TEST_ADMIN_DSN", "postgresql://sunowl:sunowl@localhost:5432/postgres")


async def _admin(sql: str) -> None:
    conn = await asyncpg.connect(ADMIN_DSN, timeout=3)
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


@pytest.fixture
def db_url() -> Iterator[str]:
    """A fresh, empty database per test (local PostgreSQL from scripts/setup.sh)."""
    name = f"sunowl_t_{uuid.uuid4().hex[:10]}"
    try:
        asyncio.run(_admin(f"CREATE DATABASE {name}"))
    except (OSError, asyncpg.PostgresError) as e:
        pytest.skip(f"PostgreSQL yok: {e}")
    base = ADMIN_DSN.rsplit("/", 1)[0].replace("postgresql://", "postgresql+asyncpg://")
    yield f"{base}/{name}"
    for attempt in range(5):  # FORCE cannot terminate autovacuum workers of another role: retry
        try:
            asyncio.run(_admin(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
            break
        except asyncpg.InsufficientPrivilegeError:
            time.sleep(0.2 * (attempt + 1))
