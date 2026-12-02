import asyncio
import contextlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import pytest

from sunowl.collector.poller import Reading
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import MeasurementWriter, plain_dsn
from sunowl.drivers.profile import Group

T0 = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)


class TcpProxy:
    """Forwards to PostgreSQL; down() drops all connections and refuses new ones."""

    def __init__(self, target_port: int = 5432) -> None:
        self.target_port = target_port
        self.port = 0
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    async def up(self) -> None:
        self._server = await asyncio.start_server(self._on_conn, "127.0.0.1", self.port, reuse_address=True)
        self.port = self._server.sockets[0].getsockname()[1]

    async def down(self) -> None:
        if self._server:
            self._server.close()
            for w in list(self._writers):
                w.close()
            await self._server.wait_closed()
            self._server = None

    async def _on_conn(self, r1: asyncio.StreamReader, w1: asyncio.StreamWriter) -> None:
        try:
            r2, w2 = await asyncio.open_connection("127.0.0.1", self.target_port)
        except OSError:
            w1.close()
            return
        self._writers |= {w1, w2}

        async def pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
            with contextlib.suppress(Exception):
                while data := await r.read(65536):
                    w.write(data)
                    await w.drain()
            w.close()

        await asyncio.gather(pipe(r1, w2), pipe(r2, w1))
        self._writers -= {w1, w2}


async def _prepare(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 3))
    await eng.dispose()


def _reading(i: int, slave: int, group: Group = Group.FAST) -> Reading:
    vals = (
        {"ac_power_w": 1000.0 + i, "state": 6, "x_display_board_present": 1}
        if group is Group.FAST
        else {"serial_number": f"SN{slave}", "map_start": 4370}
    )
    return Reading(f"GES01-GW1/{slave}", T0 + timedelta(milliseconds=i), group, vals)


async def _outage_scenario(db_url: str, tmp_path: Path, outage_s: float) -> None:
    await _prepare(db_url)
    proxy = TcpProxy()
    await proxy.up()
    url = db_url.rsplit("@", 1)[0] + f"@127.0.0.1:{proxy.port}/" + db_url.rsplit("/", 1)[1]
    w = MeasurementWriter(
        url, "demo", flush_interval_s=0.05, mem_limit_rows=50, spool_dir=tmp_path / "spool", retry_max_s=0.2
    )
    q: asyncio.Queue[Reading] = asyncio.Queue()
    task = asyncio.create_task(w.run(q))

    listener = await asyncpg.connect(plain_dsn(db_url))
    notes: list[str] = []
    await listener.add_listener("live", lambda *a: notes.append(a[3]))

    sent = 0
    for s in (11, 12, 13):
        q.put_nowait(_reading(0, s, Group.STATIC))

    async def feed(seconds: float) -> None:
        nonlocal sent
        end = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < end:
            for s in (11, 12, 13):
                sent += 1
                q.put_nowait(_reading(sent, s))
            await asyncio.sleep(0.01)

    try:
        await feed(0.3)
        await proxy.down()
        await feed(outage_s)
        assert not w.stats.db_up and w.stats.flush_failures > 0
        assert w.stats.spooled > 0  # memory limit exceeded -> disk
        await proxy.up()
        await feed(0.2)
        for _ in range(200):
            if w.buffered() == 0 and q.empty():
                break
            await asyncio.sleep(0.05)
        conn = await asyncpg.connect(plain_dsn(db_url))
        try:
            n = await conn.fetchval("SELECT count(*) FROM measurements")
            assert n == sent  # nothing lost
            rows = await conn.fetch("SELECT status, last_values, static_info FROM device_status ORDER BY device_id")
            assert [r["status"] for r in rows] == ["online"] * 3
            assert json.loads(rows[0]["static_info"])["serial_number"] == "SN11"
            assert "ac_power_w" in json.loads(rows[0]["last_values"])
            extra = await conn.fetchval("SELECT extra FROM measurements LIMIT 1")
            assert json.loads(extra) == {"x_display_board_present": 1}
        finally:
            await conn.close()
        assert notes and json.loads(notes[-1])["org"] == "demo"
        assert not list((tmp_path / "spool").glob("*.jsonl"))
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await w.close()
        await listener.close()
        await proxy.down()


async def test_db_outage_no_loss(db_url: str, tmp_path: Path) -> None:
    await _outage_scenario(db_url, tmp_path, outage_s=1.0)


@pytest.mark.slow
async def test_db_outage_60s_no_loss(db_url: str, tmp_path: Path) -> None:
    await _outage_scenario(db_url, tmp_path, outage_s=60.0)


async def test_unknown_device_and_shutdown_spool(db_url: str, tmp_path: Path) -> None:
    await _prepare(db_url)
    w = MeasurementWriter(db_url, "demo", spool_dir=tmp_path / "sp")
    w.add(Reading("NOPE/1", T0, Group.FAST, {"ac_power_w": 1.0}))
    w.add(_reading(1, 11))
    assert await w.flush()
    assert w.stats.unknown_device == 1 and w.stats.written == 1
    # db unreachable at shutdown -> rows go to disk, not lost
    w2 = MeasurementWriter(db_url.replace("5432", "1"), "demo", spool_dir=tmp_path / "sp2")
    w2.add(_reading(2, 11))
    await w2.close()
    assert len(list((tmp_path / "sp2").glob("*.jsonl"))) == 1


async def test_bad_batch_is_quarantined_not_blocking(db_url: str, tmp_path: Path) -> None:
    await _prepare(db_url)
    w = MeasurementWriter(db_url, "demo", spool_dir=tmp_path / "sp", batch_rows=1)
    w.add(Reading("GES01-GW1/11", T0, Group.FAST, {"state": 2**40}))  # integer out of range -> DataError
    w.add(_reading(5, 12))
    assert await w.flush()
    assert w.stats.rejected == 1 and w.stats.written == 1 and w.buffered() == 0
    assert len(list((tmp_path / "sp").glob("rejected-*.jsonl"))) == 1
    await w.close()
