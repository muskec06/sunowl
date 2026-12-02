"""Backups: snapshot-consistent dump + manifest, restore check (temporary DB), tamper detection, retention,
structured logs."""

import asyncio
import json
import logging
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import asyncpg
import pytest

from sunowl.core.fleet import sim_fleet
from sunowl.core.logs import JsonFormatter, setup_logging
from sunowl.db.backup import (
    BackupError,
    Manifest,
    backups,
    latest_manifest,
    manifest_path,
    next_run,
    prune,
    restore_backup,
    run_backup,
    to_prune,
    verify_backup,
)
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import plain_dsn

T0 = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)

pytestmark = pytest.mark.skipif(shutil.which("pg_dump") is None, reason="pg_dump yok")


async def _seed(url: str) -> None:
    await asyncio.to_thread(upgrade, url)
    eng = make_engine(url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 3))
    await eng.dispose()
    conn = await asyncpg.connect(plain_dsn(url))
    try:
        ids = [r["id"] for r in await conn.fetch("SELECT id FROM devices ORDER BY id")]
        rows = [(T0 + timedelta(minutes=m), d, "demo", float(m), 1e6 + m) for d in ids for m in range(200)]
        await conn.copy_records_to_table(
            "measurements", records=rows, columns=["ts", "device_id", "org_id", "ac_power_w", "energy_total_wh"]
        )
    finally:
        await conn.close()


async def test_backup_and_restore_check(db_url: str, tmp_path: Path) -> None:
    await _seed(db_url)
    m = await run_backup(db_url, tmp_path, now=T0)
    dump = tmp_path / "sunowl-20260621-090000.dump"
    assert dump.exists() and manifest_path(dump).exists() and m.file == dump.name
    assert m.counts["measurements"] == 6 * 200 and m.counts["devices"] == 6 and m.counts["sites"] == 2
    assert m.schema_version is not None and len(m.sha256) == 64
    assert Manifest.read(manifest_path(dump)) == m and latest_manifest(tmp_path) == m

    r = await verify_backup(db_url, dump)
    assert r.ok, r.problems
    assert r.restored_counts == m.counts
    conn = await asyncpg.connect(plain_dsn(db_url))
    try:  # the temporary database is gone
        assert not await conn.fetchval("SELECT count(*) FROM pg_database WHERE datname LIKE 'sunowl_verify_%'")
    finally:
        await conn.close()

    # a manifest that does not match the dump is reported table by table
    bad = Manifest.read(manifest_path(dump))
    bad.counts["measurements"] += 1
    bad.write(manifest_path(dump))
    r = await verify_backup(db_url, dump)
    assert not r.ok and any("measurements" in p for p in r.problems)
    m.write(manifest_path(dump))
    # a corrupted file is caught by the checksum before restoring
    data = bytearray(dump.read_bytes())
    data[len(data) // 2] ^= 0xFF
    dump.write_bytes(bytes(data))
    r = await verify_backup(db_url, dump)
    assert not r.ok and "sha256" in r.problems[0]


async def test_backup_is_consistent_under_concurrent_writes(db_url: str, tmp_path: Path) -> None:
    await _seed(db_url)
    stop = asyncio.Event()

    async def writer() -> int:
        conn = await asyncpg.connect(plain_dsn(db_url))
        n = 0
        try:
            dev = await conn.fetchval("SELECT min(id) FROM devices")
            while not stop.is_set():
                await conn.execute(
                    "INSERT INTO measurements (ts, device_id, org_id, ac_power_w) VALUES ($1, $2, 'demo', 1)",
                    T0 + timedelta(days=1, seconds=n),
                    dev,
                )
                n += 1
                await asyncio.sleep(0)
        finally:
            await conn.close()
        return n

    task = asyncio.create_task(writer())
    await asyncio.sleep(0.2)
    m = await run_backup(db_url, tmp_path)
    stop.set()
    written = await task
    assert written > 0
    r = await verify_backup(db_url, tmp_path / m.file)
    assert r.ok, r.problems  # counts in the manifest come from the dump's own snapshot


async def test_disaster_recovery_restore(db_url: str, tmp_path: Path) -> None:
    await _seed(db_url)
    m = await run_backup(db_url, tmp_path, now=T0)
    dump = tmp_path / m.file
    conn = await asyncpg.connect(plain_dsn(db_url))
    try:  # changes after the backup (lost by the restore) and an open client connection
        await conn.execute("INSERT INTO orgs (id, name) VALUES ('after', 'After')")
        r = await restore_backup(db_url, dump, now=T0)
    finally:
        await conn.close()
    assert r.previous.endswith("_before_20260621090000") and r.restored_counts == m.counts
    conn = await asyncpg.connect(plain_dsn(db_url))
    try:
        assert await conn.fetchval("SELECT count(*) FROM orgs WHERE id = 'after'") == 0
        assert await conn.fetchval("SELECT count(*) FROM orgs") == m.counts["orgs"]
        old = await asyncpg.connect(plain_dsn(db_url).rsplit("/", 1)[0] + "/" + r.previous)
        try:  # the replaced database is kept for rollback
            assert await old.fetchval("SELECT count(*) FROM orgs WHERE id = 'after'") == 1
        finally:
            await old.close()
    finally:
        await conn.execute(f"DROP DATABASE {r.previous} WITH (FORCE)")
        await conn.close()
    dump.write_bytes(dump.read_bytes() + b"x")
    with pytest.raises(BackupError, match="sha256"):
        await restore_backup(db_url, dump)


def test_retention() -> None:
    base = datetime(2026, 1, 1, 0, 30, tzinfo=UTC)
    stamps = [base + timedelta(days=d) for d in range(60)] + [base + timedelta(days=59, hours=12)]
    doomed = set(to_prune(stamps, keep_daily=7, keep_weekly=4))
    kept = sorted(set(stamps) - doomed)
    assert max(stamps) in kept
    days = {t.date() for t in kept}
    assert all((base + timedelta(days=d)).date() in days for d in range(53, 60))  # last 7 days
    assert len({t.isocalendar()[:2] for t in kept}) >= 4
    assert len(kept) <= 7 + 4 + 1
    assert base + timedelta(days=59) not in kept  # same day, older one goes
    assert to_prune([]) == [] and to_prune([base]) == []


def test_prune_files_and_next_run(tmp_path: Path) -> None:
    base = datetime(2026, 3, 1, 23, 30, tzinfo=UTC)
    for d in range(20):
        t = base + timedelta(days=d)
        f = tmp_path / f"sunowl-{t:%Y%m%d-%H%M%S}.dump"
        f.write_bytes(b"x")
        manifest_path(f).write_text("{}")
    (tmp_path / "other.dump").write_bytes(b"x")
    removed = prune(tmp_path, keep_daily=3, keep_weekly=2)
    left = backups(tmp_path)
    assert len(left) + len(removed) == 20 and len(left) <= 5
    assert all(manifest_path(p).exists() for _, p in left) and (tmp_path / "other.dump").exists()
    assert not any(manifest_path(tmp_path / r).exists() for r in removed)
    tz = ZoneInfo("Europe/Istanbul")
    now = datetime(2026, 3, 1, 20, 0, tzinfo=UTC)  # 23:00 local
    assert next_run(now, "02:30", tz) == datetime(2026, 3, 1, 23, 30, tzinfo=UTC)
    assert next_run(datetime(2026, 3, 1, 23, 30, tzinfo=UTC), "02:30", tz) == datetime(2026, 3, 2, 23, 30, tzinfo=UTC)


def test_json_logs(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUNOWL_LOG_FORMAT", "json")
    monkeypatch.setenv("SUNOWL_LOG_LEVEL", "debug")
    setup_logging(logging.WARNING, "collector")
    try:
        logging.getLogger("sunowl.test").debug("gateway %s down", "GES01-GW1", extra={"gateway": "GES01-GW1"})
        try:
            raise ValueError("boom")
        except ValueError:
            logging.getLogger("sunowl.test").exception("şebeke")
        lines = [json.loads(x) for x in capsys.readouterr().err.strip().splitlines()]
    finally:
        setup_logging(logging.WARNING, fmt="text")
    assert lines[0]["msg"] == "gateway GES01-GW1 down" and lines[0]["gateway"] == "GES01-GW1"
    assert lines[0]["level"] == "debug" and lines[0]["process"] == "collector" and lines[0]["ts"].endswith("+00:00")
    assert lines[1]["msg"] == "şebeke" and "ValueError: boom" in lines[1]["exc"]
    assert JsonFormatter().format(logging.makeLogRecord({"msg": "x", "levelname": "INFO"})).startswith("{")
