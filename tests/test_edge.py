"""Edge collector (D-086): a site PC keeps collecting while the link to the central DB is down, survives a crash or
`docker stop` with at most seconds of readings in memory, and replays its disk spool when the link returns."""

import asyncio
import os
import signal
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import pytest

from sunowl.collector.poller import Reading
from sunowl.core.fleet import dump_fleet, sim_fleet
from sunowl.core.logs import unavailable
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import MeasurementWriter, plain_dsn
from sunowl.drivers.profile import Group

DOWN = "postgresql+asyncpg://x:y@127.0.0.1:1/none"
T0 = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)


async def _prepare(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 3))
    await eng.dispose()


def _reading(i: int, slave: int) -> Reading:
    return Reading(f"GES01-GW1/{slave}", T0 + timedelta(milliseconds=i), Group.FAST, {"ac_power_w": 1000.0 + i})


def test_unavailable() -> None:
    try:
        try:
            raise ConnectionRefusedError(111, "refused")
        except OSError as e:
            raise RuntimeError("wrapped by the ORM") from e
    except RuntimeError as e:
        assert unavailable(e)
    assert not unavailable(ValueError("bug"))


async def _count(db_url: str) -> int:
    conn = await asyncpg.connect(plain_dsn(db_url))
    try:
        return int(await conn.fetchval("SELECT count(*) FROM measurements"))
    finally:
        await conn.close()


async def test_crash_during_outage_loses_nothing_already_spooled(db_url: str, tmp_path: Path) -> None:
    await _prepare(db_url)
    spool = tmp_path / "spool"
    w = MeasurementWriter(DOWN, "demo", spool_dir=spool, spool_every_s=0, flush_interval_s=0.01)
    for i in range(50):
        w.add(_reading(i, 11 + i % 3))
    assert not await w.flush()  # link down: the buffer goes to disk although far below the memory limit
    for i in range(50, 60):
        w.add(_reading(i, 11 + i % 3))
    assert not await w.flush()  # still in the retry back-off: spilled again
    assert w.buffered() == 60 and len(list(spool.glob("spool-*.jsonl"))) == 2
    del w  # power cut: no close()

    w2 = MeasurementWriter(db_url, "demo", spool_dir=spool)  # restarted edge process, link back
    assert await w2.flush()
    await w2.close()
    assert await _count(db_url) == 60 and not list(spool.glob("*.jsonl"))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.slow
def test_edge_collector_outage_sigterm_and_replay(db_url: str, tmp_path: Path) -> None:
    """Real processes: simulator + `sunowl collect` with the central DB unreachable, stopped like `docker stop`,
    then restarted with the DB reachable: every reading taken offline arrives."""
    fleet = sim_fleet(1, 3, base_port=_free_port() - 1)
    cfg = tmp_path / "fleet.yaml"
    cfg.write_text(dump_fleet(fleet))
    asyncio.run(asyncio.to_thread(upgrade, db_url))

    async def sync() -> None:
        eng = make_engine(db_url)
        async with session_factory(eng)() as s, s.begin():
            await sync_fleet(s, fleet)
        await eng.dispose()

    asyncio.run(sync())
    spool = tmp_path / "spool"
    py = [sys.executable, "-m", "sunowl.cli"]
    sim = subprocess.Popen([*py, "sim", "--config", str(cfg), "--delay-ms", "5"], stdout=subprocess.DEVNULL)
    try:
        time.sleep(2)
        col = [*py, "collect", "--config", str(cfg), "--spool-dir", str(spool), "--report-every", "2"]
        p = subprocess.Popen(
            col, env=os.environ | {"SUNOWL_DATABASE_URL": DOWN}, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        time.sleep(8)
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=20)
        assert p.returncode == 0, err.decode()[-2000:]
        assert err.decode().count("Traceback") == 0  # one-line warnings while the DB is away
        offline = sum(1 for f in spool.glob("spool-*.jsonl") for line in f.read_text().splitlines() if line)
        readings = [int(x.split()[1]) for x in out.decode().splitlines() if x.startswith("readings:")]
        assert offline >= max(readings) > 0

        p = subprocess.Popen(col, env=os.environ | {"SUNOWL_DATABASE_URL": db_url}, stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and list(spool.glob("spool-*.jsonl")):
            time.sleep(0.5)
        p.send_signal(signal.SIGTERM)
        p.wait(timeout=20)
        assert not list(spool.glob("spool-*.jsonl"))
        assert asyncio.run(_count(db_url)) >= offline
    finally:
        sim.terminate()
        sim.wait(timeout=10)
