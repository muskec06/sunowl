"""Database backups (D-083): pg_dump custom format + a JSON manifest, retention, and a restore check.

Consistency: row counts are taken inside a REPEATABLE READ transaction whose snapshot is exported and handed to
``pg_dump --snapshot``, so the manifest describes exactly what the dump contains even while the collector writes.
``verify`` restores the dump into a temporary database and compares the schema version and every table's count.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import re
import secrets
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import asyncpg

from sunowl.db.writer import plain_dsn

NAME = re.compile(r"^sunowl-(\d{8})-(\d{6})\.dump$")
TABLES_SQL = """SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND NOT c.relispartition ORDER BY 1"""


class BackupError(RuntimeError):
    pass


@dataclass
class Manifest:
    file: str
    created_at: str
    bytes: int
    sha256: str
    schema_version: str | None
    counts: dict[str, int] = field(default_factory=dict[str, int])
    seconds: float = 0.0

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2) + "\n")

    @classmethod
    def read(cls, path: Path) -> Manifest:
        return cls(**json.loads(path.read_text()))


@dataclass
class RestoreResult:
    file: str
    database: str
    previous: str  # the replaced database, kept for rollback (drop it when satisfied)
    restored_counts: dict[str, int]
    seconds: float


async def restore_backup(url: str, dump: Path, now: datetime | None = None) -> RestoreResult:
    """Disaster recovery: restore ``dump`` into a new database, check it against its manifest, then swap it in by
    renaming (the current database is kept as ``<name>_before_<UTC stamp>``). Stop the app services first."""
    t0 = asyncio.get_running_loop().time()
    mpath = manifest_path(dump)
    if not mpath.exists():
        raise BackupError(f"manifest yok: {mpath.name}")
    m = Manifest.read(mpath)
    if _sha256(dump) != m.sha256:
        raise BackupError("sha256 uyuşmuyor (dosya bozuk/değişmiş)")
    dsn = plain_dsn(url)
    target = urlsplit(dsn).path.lstrip("/")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,40}", target):
        raise BackupError(f"veritabanı adı desteklenmiyor: {target!r}")
    temp = f"{target}_restore_{secrets.token_hex(4)}"
    previous = f"{target}_before_{(now or datetime.now(UTC)):%Y%m%d%H%M%S}"
    admin = await asyncpg.connect(_with_db(dsn, "postgres"), timeout=10)
    try:
        await admin.execute(f"CREATE DATABASE {temp}")
        try:
            libpq, env = _pg_env(_with_db(dsn, temp))
            await _run(["pg_restore", "--no-owner", "--exit-on-error", "-d", libpq, str(dump)], env)
            conn = await asyncpg.connect(_with_db(dsn, temp), timeout=10)
            try:
                counts = await _counts(conn)
                version = await _schema_version(conn)
            finally:
                await conn.close()
            bad = [t for t, n in m.counts.items() if counts.get(t) != n]
            if version != m.schema_version or bad:
                raise BackupError(f"geri yüklenen kopya manifestle uyuşmuyor: şema {version}, tablolar {bad}")
        except BaseException:
            await admin.execute(f"DROP DATABASE IF EXISTS {temp} WITH (FORCE)")
            raise
        await admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = $1 AND pid <> pg_backend_pid()",
            target,
        )
        async with admin.transaction():
            await admin.execute(f"ALTER DATABASE {target} RENAME TO {previous}")
            await admin.execute(f"ALTER DATABASE {temp} RENAME TO {target}")
    finally:
        await admin.close()
    sec = round(asyncio.get_running_loop().time() - t0, 2)
    return RestoreResult(dump.name, target, previous, counts, sec)


def manifest_path(dump: Path) -> Path:
    return dump.with_suffix(".json")


def _pg_env(dsn: str) -> tuple[str, dict[str, str]]:
    """libpq URL without the password (passed via PGPASSWORD so it never shows in `ps`)."""
    u = urlsplit(dsn)
    env = {**os.environ}
    if u.password:
        env["PGPASSWORD"] = u.password
    netloc = f"{u.username}@{u.hostname}" if u.username else (u.hostname or "")
    if u.port:
        netloc += f":{u.port}"
    return urlunsplit((u.scheme, netloc, u.path, u.query, "")), env


def _with_db(dsn: str, db: str) -> str:
    u = urlsplit(dsn)
    return urlunsplit((u.scheme, u.netloc, f"/{db}", u.query, ""))


async def _run(cmd: list[str], env: dict[str, str]) -> None:
    proc = await asyncio.create_subprocess_exec(
        *cmd, env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise BackupError(f"{cmd[0]} başarısız ({proc.returncode}): {err.decode(errors='replace').strip()[-500:]}")


async def _counts(conn: asyncpg.Connection) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in await conn.fetch(TABLES_SQL):
        n = await conn.fetchval(f'SELECT count(*) FROM public."{r["relname"]}"')
        out[r["relname"]] = int(n or 0)
    return out


async def _schema_version(conn: asyncpg.Connection) -> str | None:
    with contextlib.suppress(asyncpg.UndefinedTableError):
        return await conn.fetchval("SELECT version_num FROM alembic_version")
    return None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


async def run_backup(url: str, out_dir: Path, now: datetime | None = None) -> Manifest:
    """Dump the database to ``out_dir/sunowl-YYYYmmdd-HHMMSS.dump`` (+ .json manifest)."""
    now = now or datetime.now(UTC)
    await asyncio.to_thread(out_dir.mkdir, parents=True, exist_ok=True)
    dump = out_dir / f"sunowl-{now:%Y%m%d-%H%M%S}.dump"
    tmp = dump.with_suffix(".dump.part")
    dsn = plain_dsn(url)
    libpq, env = _pg_env(dsn)
    t0 = asyncio.get_running_loop().time()
    conn = await asyncpg.connect(dsn, timeout=10)
    try:
        tr = conn.transaction(isolation="repeatable_read", readonly=True)
        await tr.start()
        try:
            snap = await conn.fetchval("SELECT pg_export_snapshot()")
            counts = await _counts(conn)
            version = await _schema_version(conn)
            await _run(["pg_dump", "-Fc", "-Z", "6", f"--snapshot={snap}", "-f", str(tmp), "-d", libpq], env)
        finally:
            await tr.rollback()
    finally:
        await conn.close()
    tmp.rename(dump)
    m = Manifest(
        file=dump.name,
        created_at=now.isoformat(),
        bytes=dump.stat().st_size,
        sha256=_sha256(dump),
        schema_version=version,
        counts=counts,
        seconds=round(asyncio.get_running_loop().time() - t0, 2),
    )
    m.write(manifest_path(dump))
    return m


@dataclass
class VerifyResult:
    ok: bool
    file: str
    problems: list[str]
    restored_counts: dict[str, int]
    seconds: float


async def verify_backup(url: str, dump: Path) -> VerifyResult:
    """Restore ``dump`` into a temporary database and compare it with its manifest; the temp DB is dropped."""
    t0 = asyncio.get_running_loop().time()
    problems: list[str] = []
    mpath = manifest_path(dump)
    if not mpath.exists():
        raise BackupError(f"manifest yok: {mpath.name}")
    m = Manifest.read(mpath)
    if _sha256(dump) != m.sha256:
        return VerifyResult(False, dump.name, ["sha256 uyuşmuyor (dosya bozuk/değişmiş)"], {}, 0.0)
    dsn = plain_dsn(url)
    temp = f"sunowl_verify_{secrets.token_hex(4)}"
    admin = await asyncpg.connect(dsn, timeout=10)
    counts: dict[str, int] = {}
    try:
        await admin.execute(f"CREATE DATABASE {temp}")
        try:
            libpq, env = _pg_env(_with_db(dsn, temp))
            await _run(["pg_restore", "--no-owner", "--exit-on-error", "-d", libpq, str(dump)], env)
            conn = await asyncpg.connect(_with_db(dsn, temp), timeout=10)
            try:
                counts = await _counts(conn)
                version = await _schema_version(conn)
            finally:
                await conn.close()
            if version != m.schema_version:
                problems.append(f"şema sürümü {version} != {m.schema_version}")
            for t, n in m.counts.items():
                if counts.get(t) != n:
                    problems.append(f"{t}: {counts.get(t)} satır, beklenen {n}")
            for t in counts.keys() - m.counts.keys():
                problems.append(f"manifestte olmayan tablo: {t}")
        finally:
            await admin.execute(f"DROP DATABASE IF EXISTS {temp} WITH (FORCE)")
    except BackupError as e:
        problems.append(str(e))
    finally:
        await admin.close()
    sec = round(asyncio.get_running_loop().time() - t0, 2)
    return VerifyResult(not problems, dump.name, problems, counts, sec)


def backups(out_dir: Path) -> list[tuple[datetime, Path]]:
    out: list[tuple[datetime, Path]] = []
    for p in out_dir.glob("sunowl-*.dump"):
        mt = NAME.match(p.name)
        if mt:
            out.append((datetime.strptime(mt[1] + mt[2], "%Y%m%d%H%M%S").replace(tzinfo=UTC), p))
    return sorted(out)


def to_prune(stamps: list[datetime], keep_daily: int = 7, keep_weekly: int = 4) -> list[datetime]:
    """Keep the newest backup of each of the last ``keep_daily`` days and of each of the last ``keep_weekly`` ISO
    weeks (plus always the newest one); everything else is pruned."""
    if not stamps:
        return []
    keep: set[datetime] = {max(stamps)}
    by_day: dict[date, datetime] = {}
    by_week: dict[tuple[int, int], datetime] = {}
    for t in sorted(stamps):
        by_day[t.date()] = t
        iso = t.isocalendar()
        by_week[(iso.year, iso.week)] = t
    keep |= {by_day[d] for d in sorted(by_day)[-keep_daily:]} if keep_daily else set()
    keep |= {by_week[w] for w in sorted(by_week)[-keep_weekly:]} if keep_weekly else set()
    return sorted(t for t in stamps if t not in keep)


def prune(out_dir: Path, keep_daily: int = 7, keep_weekly: int = 4) -> list[str]:
    items = backups(out_dir)
    doomed = set(to_prune([t for t, _ in items], keep_daily, keep_weekly))
    removed: list[str] = []
    for t, p in items:
        if t in doomed:
            p.unlink(missing_ok=True)
            manifest_path(p).unlink(missing_ok=True)
            removed.append(p.name)
    return removed


def latest_manifest(out_dir: Path) -> Manifest | None:
    items = backups(out_dir)
    for _, p in reversed(items):
        if manifest_path(p).exists():
            return Manifest.read(manifest_path(p))
    return None


def next_run(now: datetime, at_local: str, tz: Any) -> datetime:
    """Next UTC instant of the local wall-clock time ``HH:MM``."""
    hh, mm = (int(x) for x in at_local.split(":"))
    local = now.astimezone(tz)
    cand = local.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if cand <= local:
        cand = (cand + timedelta(days=1)).replace(hour=hh, minute=mm)
    return cand.astimezone(UTC)


def backup_status(out_dir: Path, at: str = "") -> dict[str, Any]:
    """Heartbeat info of the backup service: newest manifest and the last restore check."""
    info: dict[str, Any] = {"dir": str(out_dir), "at": at, "count": len(backups(out_dir))}
    m = latest_manifest(out_dir)
    if m is not None:
        info["last"] = {"file": m.file, "created_at": m.created_at, "bytes": m.bytes, "rows": sum(m.counts.values())}
    v = out_dir / "last_verify.json"
    if v.exists():
        with contextlib.suppress(ValueError):
            info["verify"] = json.loads(v.read_text())
    return info
