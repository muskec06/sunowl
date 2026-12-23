"""`sunowl` command line entry point."""

from __future__ import annotations

import contextlib
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import typer

from sunowl.core.logs import log_loop_error, setup_logging

app = typer.Typer(help="SunOwl: PV fleet monitoring and control.", no_args_is_help=True)


def _heartbeat(url: str | None, service: str, org_id: str | None = None, enabled: bool = True,
               info: Callable[[], dict[str, Any]] | None = None) -> None:  # fmt: skip
    """Liveness row for the health screen and /metrics (D-084); a daemon thread, stops with the process."""
    if not enabled:
        return
    from sunowl.db.engine import database_url
    from sunowl.db.heartbeat import Heartbeat

    Heartbeat(database_url(url), service, org_id=org_id, info=info).start()


@app.command()
def sim(
    sites: int = typer.Option(10, help="Number of simulated sites"),
    inverters: int = typer.Option(35, help="Inverters per site"),
    speed: float = typer.Option(1.0, help="Time acceleration (60 = 1 min per second)"),
    seed: int = typer.Option(1, help="Random seed (reproducible weather/devices)"),
    delay_ms: float = typer.Option(40.0, help="Per-request RS-485 line delay"),
    base_port: int = typer.Option(15020, help="Site n listens on base_port + n"),
    config: Path | None = typer.Option(None, help="Fleet YAML instead of --sites/--inverters"),
    truth: Path | None = typer.Option(None, help="Append ground-truth JSON lines here"),
    truth_every: float = typer.Option(10.0, help="Truth snapshot period (real seconds)"),
    start: str | None = typer.Option(None, help="Sim start time, ISO 8601 with offset (default: now)"),
    control_port: int = typer.Option(15000, help="Fault-injection control port (JSON lines), 0 = off"),
) -> None:
    """Run the simulator fleet (Modbus TCP gateways on localhost)."""
    import asyncio
    from datetime import datetime

    from sunowl.core.fleet import load_fleet, sim_fleet
    from sunowl.sim.clock import SimClock
    from sunowl.sim.faults import FaultController
    from sunowl.sim.fleet import SimFleet

    fleet = load_fleet(config) if config else sim_fleet(sites, inverters, base_port=base_port)
    hosts = {g.host for s in fleet.sites for g in s.gateways}
    if hosts - {"127.0.0.1", "localhost", "0.0.0.0"}:
        raise typer.BadParameter(f"sim yalnızca yerel adreslerde dinler: {sorted(hosts)}")
    clock = SimClock(datetime.fromisoformat(start) if start else None, speed=speed)

    async def run() -> None:
        sf = SimFleet(fleet, clock, seed=seed, delay_ms=delay_ms)
        bound = await sf.start()
        typer.echo(
            f"sim: {len(bound)} gateway, {fleet.device_count()} cihaz, port {min(bound.values())}-{max(bound.values())}"
        )
        if control_port:
            await FaultController(sf).serve(port=control_port)
        tasks = [asyncio.create_task(sf.write_truth(truth, truth_every))] if truth else []
        try:
            await asyncio.Event().wait()
        finally:
            for t in tasks:
                t.cancel()
            await sf.stop()

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run())


@app.command("sim-ctl")
def sim_ctl(
    command: str = typer.Argument(
        ..., help='JSON, e.g. \'{"op":"inject","kind":"busy","gateway":"GES01-GW1","slave":11}\''
    ),
    port: int = typer.Option(15000, help="Simulator control port"),
) -> None:
    """Send a fault-injection command to a running simulator."""
    import asyncio
    import json

    from sunowl.sim.faults import send_command

    resp = asyncio.run(send_command(json.loads(command), port=port))
    typer.echo(json.dumps(resp)[:2000])
    raise typer.Exit(code=0 if resp.get("ok") else 1)


@app.command("import-legacy")
def import_legacy_cmd(
    source: Path = typer.Argument(..., help="Legacy inverters.json"),
    out: Path = typer.Option(Path("data/fleet.yaml"), "-o", "--out", help="Output fleet YAML"),
    site: str = typer.Option("GES01", help="Site code for single-gateway files"),
    host: str | None = typer.Option(None, help="Gateway host if the file has none"),
    org: str = typer.Option("default", help="Org id"),
    nominal_kw: float = typer.Option(27.6, help="Default nominal kW when missing"),
) -> None:
    """Convert the legacy script's inverters.json to a fleet YAML."""
    import json

    from sunowl.core.fleet import dump_fleet, parse_fleet
    from sunowl.core.legacy import import_legacy

    res = import_legacy(
        json.loads(source.read_text(encoding="utf-8")), site=site, org_id=org, host=host, nominal_kw=nominal_kw
    )
    for w in res.warnings:
        typer.echo(f"uyarı: {w}")
    if res.errors or res.fleet is None:
        for e in res.errors:
            typer.echo(f"hata: {e}", err=True)
        raise typer.Exit(code=1)
    parse_fleet(res.fleet.model_dump(mode="json"))  # full validation incl. profiles
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dump_fleet(res.fleet), encoding="utf-8")
    typer.echo(f"{out}: {len(res.fleet.sites)} saha, {res.fleet.device_count()} cihaz, {len(res.warnings)} uyarı")


collect_app = typer.Typer(help="Collector: read gateways, write measurements, track comm health.")
app.add_typer(collect_app, name="collect")


@collect_app.callback(invoke_without_command=True)
def collect(
    ctx: typer.Context,
    config: Path = typer.Option(Path("data/fleet.yaml"), help="Fleet config path"),
    report_every: float = typer.Option(30.0, help="Print round stats every N seconds"),
    db: bool = typer.Option(True, help="Write measurements to the database ($SUNOWL_DATABASE_URL)"),
    url: str | None = typer.Option(None, help="DB URL override"),
    spool_dir: Path = typer.Option(Path("data/spool"), help="Disk buffer while the DB is down"),
    health_every: float = typer.Option(5.0, help="Comm health check period (s)"),
    commands: bool = typer.Option(True, help="Execute approved commands from the command table"),
    read_only: bool = typer.Option(
        False, "--read-only", help="Field pilot: no command executor / keepalive, every gateway write-locked"
    ),
) -> None:
    """Run the collector (reads gateways, writes measurements and comm health)."""
    if ctx.invoked_subcommand is not None:
        return
    import asyncio
    import logging

    from sunowl.collector.health import HealthMonitor
    from sunowl.collector.poller import Reading
    from sunowl.collector.service import Collector
    from sunowl.core.fleet import load_fleet
    from sunowl.drivers.profile import Group, load_profiles

    setup_logging(logging.WARNING, "collector")
    fleet = load_fleet(config)
    if read_only:
        from sunowl.collector.probe import read_only as lock_all

        fleet, commands = lock_all(fleet), False
        typer.echo("read-only: komut yürütücü kapalı, tüm gateway'ler yazmaya kilitli")
    _heartbeat(url, "collector", fleet.org.id, db)

    async def run() -> None:
        import signal

        from sunowl.db.engine import database_url
        from sunowl.db.health_store import HealthStore
        from sunowl.db.writer import MeasurementWriter

        main = asyncio.current_task()
        assert main is not None
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, main.cancel)  # docker stop: spool, then exit
        profiles = load_profiles()
        col = Collector(fleet, profiles)
        col.start()
        monitor = HealthMonitor(col.workers, col.pollers)
        writer = MeasurementWriter(database_url(url), fleet.org.id, spool_dir=spool_dir) if db else None
        store = HealthStore(database_url(url), fleet.org.id) if db else None
        wq: asyncio.Queue[Reading] = asyncio.Queue()
        wtask = asyncio.create_task(writer.run(wq)) if writer else None
        runner = None
        ktask: asyncio.Task[None] | None = None
        if db and commands:
            from sunowl.control.executor import Executor
            from sunowl.control.keepalive import KeepAlive
            from sunowl.control.runner import CommandRunner

            runner = CommandRunner(database_url(url), fleet.org.id, Executor(col.workers, profiles))
            keepalive = KeepAlive(runner.sessions, fleet.org.id, runner.executor, gate=runner.gate)
            ktask = asyncio.create_task(keepalive.run())
        rtask = asyncio.create_task(runner.run()) if runner else None
        from sunowl.alarms.service import AlarmService
        from sunowl.db.engine import make_engine, session_factory

        db_engine = make_engine(database_url(url)) if db else None
        alarms = AlarmService(fleet, profiles, session_factory(db_engine) if db_engine else None)
        await alarms.start()
        n = 0
        loop = asyncio.get_running_loop()
        next_report = loop.time() + report_every
        next_health = loop.time() + health_every
        try:
            while True:
                try:
                    reading = await asyncio.wait_for(col.readings.get(), timeout=1)
                    n += 1
                    alarms.observe(reading)
                    if writer is not None:
                        wq.put_nowait(reading)
                except TimeoutError:
                    pass
                if loop.time() >= next_health:
                    next_health += health_every
                    events = monitor.check()
                    for e in events:
                        logging.getLogger("sunowl.health").warning(e.message)
                    if store is not None:
                        await store.save(monitor.snapshot, events, monitor.devices)
                    await alarms.tick(events)
                if loop.time() >= next_report:
                    next_report += report_every
                    for code, p in col.pollers.items():
                        r = p.metrics.last(Group.FAST)
                        if r:
                            typer.echo(
                                f"{code}: fast {r.duration_s:.1f}s {r.requests} req {r.errors} err {r.skipped} skip"
                            )
                    typer.echo(f"readings: {n}")
                    if writer is not None:
                        st = writer.stats
                        typer.echo(
                            f"db: {'up' if st.db_up else 'DOWN'} written {st.written} buffered {writer.buffered()}"
                        )
        finally:
            for task in (ktask, rtask):
                if task is not None:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
            if runner is not None:
                await runner.close()
            if db_engine is not None:
                await db_engine.dispose()
            await col.stop()
            if wtask is not None:
                wtask.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await wtask
            if writer is not None:
                while not wq.empty():
                    writer.add(wq.get_nowait())
                await writer.close()
            if store is not None:
                await store.close()

    with contextlib.suppress(KeyboardInterrupt, asyncio.CancelledError):
        asyncio.run(run())


@app.command()
def probe(
    site: str = typer.Option(..., help="Site code, e.g. GES01"),
    config: Path = typer.Option(Path("data/fleet.yaml"), help="Fleet config path"),
    rounds: int = typer.Option(3, min=1, max=20, help="Rounds per register group"),
    pause: float = typer.Option(2.0, help="Pause between rounds (s)"),
    out: Path | None = typer.Option(None, help="Write the Markdown report here (e.g. data/pilot/ges01-probe.md)"),
) -> None:
    """Read-only field check: plausibility, word order, latency, suggested polling (faz-10/01a). Never writes."""
    import asyncio
    import logging

    from sunowl.collector.probe import probe_site
    from sunowl.core.fleet import load_fleet
    from sunowl.drivers.profile import load_profiles

    setup_logging(logging.WARNING, "probe")
    rep = asyncio.run(probe_site(load_fleet(config), site, load_profiles(), rounds=rounds, pause_s=pause))
    md = rep.to_markdown()
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
    typer.echo(md)
    raise typer.Exit(0 if rep.ok else 1)


@collect_app.command("status")
def collect_status(
    url: str | None = typer.Option(None, help="DB URL override"),
    org: str | None = typer.Option(None, help="Org id (default: all)"),
) -> None:
    """One-screen communication summary from the database."""
    import asyncio

    from sunowl.db.engine import database_url
    from sunowl.db.status import format_status, load_status

    typer.echo(format_status(asyncio.run(load_status(database_url(url), org))))


@app.command()
def notify(
    config: Path = typer.Option(Path("data/fleet.yaml"), help="Fleet config path (notify: rules)"),
    url: str | None = typer.Option(None, help="DB URL override"),
    poll: float = typer.Option(5.0, help="Outbox poll period (s)"),
    test: bool = typer.Option(False, "--test", help="Test mode: log messages instead of sending them"),
    send_test: bool = typer.Option(False, "--send-test", help="Send one test message per rule and exit"),
) -> None:
    """Send alarm notifications (Telegram / e-mail) from the outbox; secrets from .env."""
    import asyncio
    import logging
    import signal

    from sunowl.alarms.channels import ChannelError, NotifySecrets, build_channels
    from sunowl.alarms.notify import Notifier
    from sunowl.core.fleet import load_fleet
    from sunowl.db.engine import database_url, make_engine, session_factory
    from sunowl.db.notify_policy import publish_file_policy
    from sunowl.db.schema import OrgRow

    setup_logging(logging.INFO if test else logging.WARNING, "notify")
    fleet = load_fleet(config)
    _heartbeat(url, "notify", fleet.org.id, not send_test)
    channels = build_channels(NotifySecrets(), test=test)

    async def run() -> None:
        eng = make_engine(database_url(url))
        notifier = Notifier(fleet.org.id, fleet.notify, channels, session_factory(eng))
        if send_test:
            try:
                rules = (await notifier.effective()).rules  # rules saved in the web win over fleet.yaml
            finally:
                await eng.dispose()
            for r in rules:
                ch = channels.get(r.channel)
                try:
                    if ch is None:
                        raise ChannelError(f"{r.channel} not configured (.env)")
                    for to in r.to:
                        await ch.send(to, "[SunOwl] Test", f"SunOwl test mesajı ({r.name})")
                    typer.echo(f"{r.name}: ok")
                except ChannelError as e:
                    typer.echo(f"{r.name}: {e}")
            return
        async with session_factory(eng)() as s, s.begin():
            org = await s.get(OrgRow, fleet.org.id, with_for_update=True)
            if org is not None:
                publish_file_policy(org, fleet.notify)
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set)
        try:
            await notifier.run(stop, poll)
        finally:
            await eng.dispose()

    asyncio.run(run())


@app.command()
def schedule(
    config: Path = typer.Option(Path("data/fleet.yaml"), help="Fleet config path"),
    url: str | None = typer.Option(None, help="DB URL override"),
    period: float = typer.Option(60.0, help="Plan check period (s)"),
    lease: float = typer.Option(300.0, help="Limit lease (s): limits lapse this long after the scheduler stops"),
) -> None:
    """Automatic curtailment: write the rule plan to the command table (sites with auto mode on)."""
    import asyncio
    import logging
    import signal

    from sunowl.core.fleet import load_fleet
    from sunowl.curtail.scheduler import Scheduler
    from sunowl.db.engine import database_url, make_engine, session_factory

    setup_logging(logging.INFO, "schedule")
    fleet = load_fleet(config)
    _heartbeat(url, "schedule", fleet.org.id)

    async def run() -> None:
        eng = make_engine(database_url(url))
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set)
        try:
            await Scheduler(fleet, session_factory(eng), lease_s=lease).run(stop, period)
        finally:
            await eng.dispose()

    asyncio.run(run())


@app.command()
def rollup(
    org: str = typer.Option("demo", help="Org id"),
    day: str | None = typer.Option(None, help="Local day YYYY-MM-DD (default: today and yesterday)"),
    days: int = typer.Option(1, help="Number of days from --day"),
    watch: bool = typer.Option(False, help="Keep refreshing today and yesterday"),
    period: float = typer.Option(900.0, help="--watch period (s)"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Daily energy rollup: energy (counter), curtailment loss, availability per device -> energy_daily."""
    import asyncio
    import logging
    import signal
    from datetime import date, timedelta

    from sunowl.analytics.rollup import Rollup, rollup_day
    from sunowl.db.engine import database_url, make_engine, session_factory

    setup_logging(logging.INFO, "rollup")
    _heartbeat(url, "rollup", org, watch)

    async def run() -> None:
        eng = make_engine(database_url(url))
        sf = session_factory(eng)
        try:
            if watch:
                stop = asyncio.Event()
                loop = asyncio.get_running_loop()
                for sig in (signal.SIGINT, signal.SIGTERM):
                    loop.add_signal_handler(sig, stop.set)
                await Rollup(org, sf).run(stop, period)
            elif day is None:
                typer.echo(f"{await Rollup(org, sf).tick()} satır")
            else:
                first = date.fromisoformat(day)
                for i in range(days):
                    async with sf() as s, s.begin():
                        n = await rollup_day(s, org, first + timedelta(days=i))
                    typer.echo(f"{first + timedelta(days=i)}: {n} satır")
        finally:
            await eng.dispose()

    asyncio.run(run())


@app.command()
def report(
    site: str = typer.Argument(..., help="Site code, e.g. GES01"),
    day: str | None = typer.Option(None, help="Local day YYYY-MM-DD (daily report)"),
    month: str | None = typer.Option(None, help="YYYY-MM (monthly report)"),
    fmt: str = typer.Option("pdf", "--format", help="pdf | xlsx | html"),
    out: Path | None = typer.Option(None, "-o", "--out", help="Output file (default: sunowl-<site>-<period>.<fmt>)"),
    org: str = typer.Option("demo", help="Org id"),
    lang: str = typer.Option("tr", help="tr | en"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Site report from the daily rollup (run `sunowl rollup` first)."""
    import asyncio
    from datetime import date, timedelta

    from sqlalchemy import select

    from sunowl.db.engine import database_url, make_engine, session_factory
    from sunowl.db.schema import SiteRow
    from sunowl.reports.data import build_site_report
    from sunowl.reports.render import to_html, to_pdf, to_xlsx

    if (day is None) == (month is None) or fmt not in ("pdf", "xlsx", "html") or lang not in ("tr", "en"):
        raise typer.BadParameter("--day veya --month (yalnız biri); --format pdf|xlsx|html; --lang tr|en")
    if day is not None:
        start = end = date.fromisoformat(day)
    else:
        start = date.fromisoformat(f"{month}-01")
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)

    async def run() -> None:
        eng = make_engine(database_url(url))
        try:
            async with session_factory(eng)() as s:
                site_id = await s.scalar(select(SiteRow.id).where(SiteRow.org_id == org, SiteRow.code == site))
                if site_id is None:
                    raise typer.BadParameter(f"saha yok: {site}")
                rep = await build_site_report(s, org, site_id, start, end)
        finally:
            await eng.dispose()
        body = to_html(rep, lang).encode() if fmt == "html" else (to_pdf if fmt == "pdf" else to_xlsx)(rep, lang)
        path = out or Path(f"sunowl-{rep.site_code}-{rep.period}.{fmt}")
        path.write_bytes(body)
        typer.echo(f"{path} ({len(body)} bayt)")

    asyncio.run(run())


@app.command()
def reports(
    config: Path = typer.Option(Path("data/fleet.yaml"), help="Fleet config path (reports: recipients)"),
    watch: bool = typer.Option(False, help="Keep running: queue and send at send_at every day"),
    test: bool = typer.Option(False, help="Do not e-mail; log what would be sent"),
    period: float = typer.Option(60.0, help="--watch period (s)"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """E-mail daily / monthly site reports (PDF/Excel) to the configured recipients; SMTP from .env."""
    import asyncio
    import logging
    import signal

    from sunowl.alarms.channels import EmailChannel, NotifySecrets
    from sunowl.core.fleet import load_fleet
    from sunowl.db.engine import database_url, make_engine, session_factory
    from sunowl.reports.delivery import FakeMailer, Mailer, ReportDelivery

    setup_logging(logging.INFO, "reports")
    fleet = load_fleet(config)
    _heartbeat(url, "reports", fleet.org.id, watch)
    sec = NotifySecrets()
    mailer: Mailer | None
    if test:
        mailer = FakeMailer()
    elif sec.smtp_host and sec.smtp_from:
        pw = sec.smtp_password.get_secret_value() if sec.smtp_password else None
        mailer = EmailChannel(sec.smtp_host, sec.smtp_port, sec.smtp_from, sec.smtp_user, pw, sec.smtp_starttls)
    elif watch:  # as a service: wait instead of a restart loop (the container is recreated when .env changes)
        mailer = None
        logging.getLogger("sunowl.reports").warning("SMTP ayarı yok (.env: SUNOWL_SMTP_*): rapor gönderilmeyecek")
    else:
        raise typer.BadParameter("SMTP ayarı yok (.env: SUNOWL_SMTP_HOST, SUNOWL_SMTP_FROM); denemek için --test")
    if not fleet.reports.recipients:
        typer.echo("uyarı: reports.recipients boş, gönderilecek rapor yok")

    async def run() -> None:
        stop = asyncio.Event()
        if watch:
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, stop.set)
        if mailer is None:
            await stop.wait()
            return
        eng = make_engine(database_url(url))
        rd = ReportDelivery(fleet.org.id, fleet.reports, mailer, session_factory(eng))
        try:
            if watch:
                await rd.run(stop, period)
            else:
                q, sent, errors = await rd.tick()
                typer.echo(f"kuyruğa {q}, gönderildi {sent}, hata {errors}")
            if isinstance(mailer, FakeMailer):
                for to, subject, _, files in mailer.sent:
                    typer.echo(f"[test] {to}: {subject} {files}")
        finally:
            await eng.dispose()

    asyncio.run(run())


prices_app = typer.Typer(help="Market prices (PTF).")
app.add_typer(prices_app, name="prices")


@prices_app.command("fetch")
def prices_fetch(
    config: Path = typer.Option(Path("data/fleet.yaml"), help="Fleet config path (org id)"),
    provider: str = typer.Option("sim", help="Price source: sim (synthetic) | epias (needs SUNOWL_EPIAS_* in .env)"),
    day: str | None = typer.Option(None, help="Local day YYYY-MM-DD (default: today, and tomorrow after 14:05)"),
    watch: bool = typer.Option(False, help="Keep today/tomorrow complete (service mode)"),
    period: float = typer.Option(300.0, help="--watch check period (s); failures back off 5..60 min"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Fetch hourly prices (PTF) into the database once, or keep them complete with --watch."""
    import asyncio
    import signal
    from datetime import UTC, date, datetime

    from sunowl.core.fleet import load_fleet
    from sunowl.db.engine import database_url, make_engine, session_factory
    from sunowl.prices.epias import EpiasProvider, EpiasSecrets
    from sunowl.prices.provider import PriceProvider, PriceUnavailable, SimPriceProvider
    from sunowl.prices.store import PriceFetcher, upsert_prices

    if provider not in ("sim", "epias"):
        raise typer.BadParameter("sim veya epias")
    setup_logging(logging.INFO, "prices")
    org_id = load_fleet(config).org.id
    secrets = EpiasSecrets()
    if provider == "epias" and not secrets.configured:
        msg = (
            "EPİAŞ hesabı tanımlı değil (.env: SUNOWL_EPIAS_USERNAME / SUNOWL_EPIAS_PASSWORD); "
            "elle fiyat girişi kullanılabilir"
        )
        if not watch:
            typer.echo(msg, err=True)
            raise typer.Exit(2)
        logging.getLogger("sunowl.prices").warning(msg)

    async def run() -> str:
        eng = make_engine(database_url(url))
        src: PriceProvider | None = (
            SimPriceProvider() if provider == "sim" else EpiasProvider(secrets) if secrets.configured else None
        )
        stop = asyncio.Event()
        try:
            sf = session_factory(eng)
            if src is None:  # service without credentials: stay up quietly instead of a restart loop
                loop = asyncio.get_running_loop()
                for sig in (signal.SIGINT, signal.SIGTERM):
                    loop.add_signal_handler(sig, stop.set)
                await stop.wait()
                return "durdu"
            if day:
                try:
                    prices = await src.fetch_day(date.fromisoformat(day))
                except PriceUnavailable as e:
                    typer.echo(str(e), err=True)
                    raise typer.Exit(1) from None
                async with sf() as s, s.begin():
                    await upsert_prices(s, org_id, prices, src.name, datetime.now(UTC))
                lo, hi = min(p.price for p in prices), max(p.price for p in prices)
                return f"{day}: {len(prices)} saat, {lo:.2f}…{hi:.2f} TL/MWh ({src.name})"
            fetcher = PriceFetcher(org_id, src, sf)
            if not watch:
                return str(await fetcher.tick())
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, stop.set)
            while not stop.is_set():
                try:
                    await fetcher.tick()
                except Exception as e:  # DB away etc.: keep the service alive
                    log_loop_error(logging.getLogger("sunowl.prices"), "price fetch", e)
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), period)
            return "durdu"
        finally:
            if isinstance(src, EpiasProvider):
                await src.aclose()
            await eng.dispose()

    typer.echo(asyncio.run(run()))


@app.command()
def sunspec(
    host: str = typer.Option("127.0.0.1", help="Gateway host (simulator only until Faz 10)"),
    port: int = typer.Option(15021, help="Modbus TCP port"),
    slave: int = typer.Option(1, help="Slave (unit) id"),
    revert_s: int = typer.Option(600, help="Dynamic limit revert timeout written with each limit (s)"),
    sim_profile: bool = typer.Option(False, "--sim-profile", help="Print the simulator reference profile"),
) -> None:
    """Discover a SunSpec device and print its generated profile (YAML) for sunowl/drivers/profiles/."""
    import asyncio

    from sunowl.drivers import sunspec as ss

    if sim_profile:
        typer.echo(
            ss.profile_yaml(
                ss.sim_profile(),
                "Generated by sunowl.drivers.sunspec.sim_profile() - do not edit by hand.\n"
                "Regenerate: uv run sunowl sunspec --sim-profile > sunowl/drivers/profiles/sunspec_sim.yaml",
            ),
            nl=False,
        )
        return
    if host not in ("127.0.0.1", "localhost"):  # CLAUDE.md: no reads from real devices before Faz 10
        raise typer.BadParameter("Faz 10'a kadar yalnızca yerel simülatör okunur")
    from sunowl.drivers.transport import PymodbusTransport

    async def run() -> str:
        t = PymodbusTransport(host, port, timeout_s=2.0)
        if not await t.connect():
            raise typer.BadParameter(f"bağlanılamadı: {host}:{port}")
        try:
            prof = await ss.discover_profile(lambda a, n: t.read(slave, 3, a, n), revert_s=revert_s)
        finally:
            t.close()
        return ss.profile_yaml(prof, f"Generated by `sunowl sunspec` (slave {slave}); verify before use.")

    typer.echo(asyncio.run(run()), nl=False)


@app.command()
def api(
    host: str | None = typer.Option(None, help="Bind host (default: $SUNOWL_HOST or 127.0.0.1)"),
    port: int | None = typer.Option(None, help="Port (default: $SUNOWL_PORT or 8000)"),
) -> None:
    """Run the FastAPI server."""
    import uvicorn

    from sunowl.api.app import create_app
    from sunowl.api.settings import get_settings

    s = get_settings()
    setup_logging(logging.getLevelNamesMapping().get(s.log_level.upper(), logging.INFO), "api")
    s = s.model_copy(
        update={"host": host or s.host, "port": port or s.port}
    )  # the key and cookie rules follow the host
    try:
        web = create_app(s)
    except ValueError as e:
        typer.echo(f"hata: {e}", err=True)
        raise typer.Exit(code=1) from None
    uvicorn.run(web, host=s.host, port=s.port, log_level=s.log_level, log_config=None)


@app.command()
def bench(
    sites: int = typer.Option(10),
    inverters: int = typer.Option(35),
    duration_s: float = typer.Option(120, help="Real seconds per run"),
    speed: float = typer.Option(60, help="Simulator time acceleration"),
    runs: int = typer.Option(2, help="Runs to average (D-021)"),
    start: str | None = typer.Option(None, help="Sim start (ISO 8601 with offset); 'night' = local midnight"),
    out: Path = typer.Option(Path("evals/bench_last.json"), help="Result file"),
    baseline: Path = typer.Option(Path("evals/bench_baseline.json"), help="Baseline to compare against"),
    save_baseline: bool = typer.Option(False, help="Write the result as the new baseline"),
    url: str | None = typer.Option(None, help="DB URL; a '<name>_bench' database is recreated next to it"),
) -> None:
    """End-to-end performance benchmark on the simulator fleet."""
    import asyncio
    import json
    import logging
    from dataclasses import asdict
    from datetime import datetime

    from sunowl.bench import average, compare, night_start, run_bench, save

    logging.basicConfig(level=logging.ERROR)
    t0 = night_start() if start == "night" else datetime.fromisoformat(start) if start else None
    results = []
    for i in range(runs):
        r = asyncio.run(
            run_bench(sites=sites, inverters=inverters, duration_s=duration_s, speed=speed, start=t0, url=url)
        )
        typer.echo(f"run {i + 1}: {json.dumps(asdict(r), ensure_ascii=False)}")
        results.append(r)
    avg = average(results)
    save(out, avg)
    if save_baseline:
        save(baseline, avg)
        typer.echo(f"baseline: {baseline}")
    elif baseline.exists():
        regressions = compare(avg, json.loads(baseline.read_text()))
        typer.echo("temel ile kıyas: " + ("; ".join(regressions) if regressions else "gerileme yok"))
    typer.echo(f"passed: {avg['passed']}")
    raise typer.Exit(code=0 if avg["passed"] else 1)


db_app = typer.Typer(help="Database migrations.", no_args_is_help=True)
config_app = typer.Typer(help="Fleet configuration.", no_args_is_help=True)
app.add_typer(db_app, name="db")
app.add_typer(config_app, name="config")


@db_app.command("upgrade")
def db_upgrade(url: str | None = typer.Option(None, help="DB URL (default: $SUNOWL_DATABASE_URL)")) -> None:
    """Apply migrations up to head."""
    from sunowl.db.migrate import upgrade

    upgrade(url)
    typer.echo("db: head")


@db_app.command("downgrade")
def db_downgrade(
    revision: str = typer.Argument("base"),
    url: str | None = typer.Option(None, help="DB URL (default: $SUNOWL_DATABASE_URL)"),
) -> None:
    """Revert migrations (default: everything)."""
    from sunowl.db.migrate import downgrade

    downgrade(url, revision)
    typer.echo(f"db: {revision}")


@config_app.command("demo")
def config_demo(
    sites: int = typer.Option(2, help="Simulated sites"),
    inverters: int = typer.Option(5, help="Inverters per site"),
    org: str = typer.Option("demo", help="Org id"),
    org_name: str = typer.Option("Demo Org", help="Org display name"),
) -> None:
    """Print a simulator fleet YAML (gateways on 127.0.0.1; for demos and the install test, never real IPs)."""
    from sunowl.core.fleet import dump_fleet, sim_fleet
    from sunowl.core.models import Org

    fleet = sim_fleet(sites, inverters).model_copy(update={"org": Org(id=org, name=org_name)})
    typer.echo(dump_fleet(fleet), nl=False)


@config_app.command("sync")
def config_sync(
    config: Path = typer.Option(Path("data/fleet.yaml"), help="Fleet config path"),
    url: str | None = typer.Option(None, help="DB URL (default: $SUNOWL_DATABASE_URL)"),
) -> None:
    """Upsert fleet.yaml into the database (removed items are deactivated)."""
    import asyncio

    from sunowl.core.fleet import load_fleet
    from sunowl.db.engine import make_engine, session_factory
    from sunowl.db.sync import sync_fleet

    fleet = load_fleet(config)

    async def run() -> str:
        engine = make_engine(url)
        try:
            async with session_factory(engine)() as s, s.begin():
                return (await sync_fleet(s, fleet)).summary()
        finally:
            await engine.dispose()

    typer.echo(f"config sync: {asyncio.run(run())}")


user_app = typer.Typer(help="Users.", no_args_is_help=True)
app.add_typer(user_app, name="user")


@user_app.command("add")
def user_add(
    email: str = typer.Option(..., help="E-mail (login)"),
    org: str = typer.Option(..., help="Org id (created if missing; first user becomes admin)"),
    role: str = typer.Option("viewer", help="viewer|operator|admin"),
    name: str = typer.Option("", help="Display name"),
    password: str = typer.Option(..., prompt=True, hide_input=True, confirmation_prompt=True),
    temporary: bool = typer.Option(False, "--temporary", help="The user must change this password at the first login"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Create a user."""
    import asyncio

    from sunowl.api.admin import add_user
    from sunowl.db.engine import make_engine, session_factory

    async def run() -> str:
        engine = make_engine(url)
        try:
            async with session_factory(engine)() as s, s.begin():
                u = await add_user(
                    s, email=email, password=password, org_id=org, role=role, name=name, temporary=temporary
                )
                return f"{u.email} ({u.role}, org {u.org_id}) id={u.id}"
        finally:
            await engine.dispose()

    try:
        typer.echo(f"kullanıcı eklendi: {asyncio.run(run())}")
    except ValueError as e:
        typer.echo(f"hata: {e}", err=True)
        raise typer.Exit(code=1) from None


@user_app.command("reset-password")
def user_reset_password(
    email: str = typer.Option(..., help="E-mail (login)"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Give a user a temporary password (e.g. the only admin is locked out); their sessions end."""
    import asyncio

    from sunowl.api.admin import reset_password
    from sunowl.db.engine import make_engine, session_factory
    from sunowl.db.schema import UserRow

    async def run() -> str:
        from sqlalchemy import select

        engine = make_engine(url)
        try:
            async with session_factory(engine)() as s, s.begin():
                u = await s.scalar(select(UserRow).where(UserRow.email == email.strip().lower()))
                if u is None:
                    raise ValueError(f"kullanıcı yok: {email}")
                return reset_password(s, u, actor="cli")
        finally:
            await engine.dispose()

    try:
        typer.echo(f"geçici şifre: {asyncio.run(run())}  (ilk girişte değiştirilecek)")
    except ValueError as e:
        typer.echo(f"hata: {e}", err=True)
        raise typer.Exit(code=1) from None


org_app = typer.Typer(help="Orgs (tenants): platform operator commands.", no_args_is_help=True)
app.add_typer(org_app, name="org")


def _org_run(fn, url: str | None) -> str:  # type: ignore[no-untyped-def]  # fn: async (session) -> str
    import asyncio

    from sunowl.db.engine import make_engine, session_factory

    async def run() -> str:
        engine = make_engine(url)
        try:
            async with session_factory(engine)() as s, s.begin():
                return str(await fn(s))
        finally:
            await engine.dispose()

    try:
        return asyncio.run(run())
    except ValueError as e:
        typer.echo(f"hata: {e}", err=True)
        raise typer.Exit(code=1) from None


@org_app.command("add")
def org_add(
    org_id: str = typer.Argument(..., help="Org id (lowercase, digits, - _)"),
    name: str = typer.Option("", help="Display name"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Create an org (then: sunowl user add --org ID for its first admin)."""
    from sunowl.db.orgs import create_org

    async def fn(s):  # type: ignore[no-untyped-def]
        o = await create_org(s, org_id, name)
        return f"org eklendi: {o.id} ({o.name})"

    typer.echo(_org_run(fn, url))


@org_app.command("list")
def org_list(url: str | None = typer.Option(None, help="DB URL override")) -> None:
    """Orgs with status, usage and limits."""
    from sunowl.db.orgs import list_orgs

    def cap(used: int, mx: int | None) -> str:
        return f"{used}/{'∞' if mx is None else mx}"

    async def fn(s):  # type: ignore[no-untyped-def]
        lines = [f"{'org':<16} {'durum':<7} {'saha':>8} {'cihaz':>10} {'kullanıcı':>10}  ad"]
        for o, u in await list_orgs(s):
            lines.append(
                f"{o.id:<16} {'aktif' if o.active else 'askıda':<7} {cap(u.sites, o.max_sites):>8} "
                f"{cap(u.devices, o.max_devices):>10} {cap(u.users, o.max_users):>10}  {o.name}"
            )
        return "\n".join(lines)

    typer.echo(_org_run(fn, url))


@org_app.command("limits")
def org_limits(
    org_id: str = typer.Argument(...),
    max_sites: int | None = typer.Option(None, help="Max active sites (omit = unlimited)"),
    max_devices: int | None = typer.Option(None, help="Max enabled devices (omit = unlimited)"),
    max_users: int | None = typer.Option(None, help="Max active users (omit = unlimited)"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Set an org's plan limits (all three at once; an omitted one becomes unlimited)."""
    from sunowl.db.orgs import limit_errors, set_limits, usage

    async def fn(s):  # type: ignore[no-untyped-def]
        o = await set_limits(s, org_id, max_sites=max_sites, max_devices=max_devices, max_users=max_users)
        errs = limit_errors(o, await usage(s, org_id))
        warn = ("\nuyarı (mevcut kullanım sınırın üstünde, yeni ekleme reddedilir): " + "; ".join(errs)) if errs else ""
        return f"sınırlar: saha {max_sites}, cihaz {max_devices}, kullanıcı {max_users}{warn}"

    typer.echo(_org_run(fn, url))


@org_app.command("suspend")
def org_suspend(
    org_id: str = typer.Argument(...), url: str | None = typer.Option(None, help="DB URL override")
) -> None:
    """Suspend an org: its users cannot log in or use the API/live stream (data and collection are kept)."""
    from sunowl.db.orgs import set_active

    async def fn(s):  # type: ignore[no-untyped-def]
        await set_active(s, org_id, False)
        return f"org askıya alındı: {org_id}"

    typer.echo(_org_run(fn, url))


@org_app.command("resume")
def org_resume(org_id: str = typer.Argument(...), url: str | None = typer.Option(None, help="DB URL override")) -> None:
    """Lift an org's suspension."""
    from sunowl.db.orgs import set_active

    async def fn(s):  # type: ignore[no-untyped-def]
        await set_active(s, org_id, True)
        return f"org yeniden aktif: {org_id}"

    typer.echo(_org_run(fn, url))


backup_app = typer.Typer(help="Database backups (pg_dump + manifest), restore check, retention.", no_args_is_help=True)
app.add_typer(backup_app, name="backup")
BACKUP_DIR = Path(os.environ.get("SUNOWL_BACKUP_DIR", "backups"))


def _backup_once(url: str | None, out: Path, keep_daily: int, keep_weekly: int, verify: bool) -> bool:
    import asyncio
    import json as _json
    from datetime import UTC, datetime

    from sunowl.db.backup import prune, run_backup, verify_backup
    from sunowl.db.engine import database_url

    log = logging.getLogger("sunowl.backup")
    m = asyncio.run(run_backup(database_url(url), out))
    log.info("backup %s %d bytes %.1f s", m.file, m.bytes, m.seconds, extra={"file": m.file, "bytes": m.bytes})
    typer.echo(f"yedek: {out / m.file} ({m.bytes / 1e6:.1f} MB, {sum(m.counts.values())} satır, {m.seconds} s)")
    ok = True
    if verify:
        r = asyncio.run(verify_backup(database_url(url), out / m.file))
        ok = r.ok
        typer.echo(
            f"doğrulama: {'tamam' if r.ok else 'HATA'} ({r.seconds} s)" + "".join(f"\n  {x}" for x in r.problems)
        )
        (out / "last_verify.json").write_text(_json.dumps({"file": r.file, "ok": r.ok, "problems": r.problems,
                                                           "at": datetime.now(UTC).isoformat(),
                                                           "seconds": r.seconds}) + "\n")  # fmt: skip
        if not r.ok:
            log.error("backup verify failed: %s", "; ".join(r.problems), extra={"file": r.file})
    removed = prune(out, keep_daily, keep_weekly)
    if removed:
        typer.echo(f"silinen eski yedek: {len(removed)}")
    return ok


@backup_app.command("run")
def backup_run(
    out: Path = typer.Option(BACKUP_DIR, "--dir", help="Backup directory ($SUNOWL_BACKUP_DIR)"),
    keep_daily: int = typer.Option(7, help="Keep the newest backup of the last N days"),
    keep_weekly: int = typer.Option(4, help="... and of the last N ISO weeks"),
    verify: bool = typer.Option(True, help="Restore into a temporary database and compare with the manifest"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """One backup now (then retention)."""
    setup_logging(logging.INFO, "backup")
    if not _backup_once(url, out, keep_daily, keep_weekly, verify):
        raise typer.Exit(code=1)


@backup_app.command("verify")
def backup_verify(
    file: Path | None = typer.Argument(None, help="Dump file (default: newest in --dir)"),
    out: Path = typer.Option(BACKUP_DIR, "--dir", help="Backup directory"),
    url: str | None = typer.Option(None, help="DB URL override (server used for the temporary database)"),
) -> None:
    """Restore check: temporary database, schema version and every table's row count vs. the manifest."""
    import asyncio

    from sunowl.db.backup import backups, verify_backup
    from sunowl.db.engine import database_url

    if file is None:
        items = backups(out)
        if not items:
            typer.echo(f"hata: {out} içinde yedek yok", err=True)
            raise typer.Exit(code=1)
        file = items[-1][1]
    r = asyncio.run(verify_backup(database_url(url), file))
    typer.echo(f"{r.file}: {'tamam' if r.ok else 'HATA'} ({r.seconds} s, {sum(r.restored_counts.values())} satır)")
    for p in r.problems:
        typer.echo(f"  {p}")
    if not r.ok:
        raise typer.Exit(code=1)


@backup_app.command("restore")
def backup_restore(
    file: Path = typer.Argument(..., help="Dump file to restore (its .json manifest must be next to it)"),
    yes: bool = typer.Option(False, "--yes", help="Confirm: replaces the live database"),
    url: str | None = typer.Option(None, help="DB URL override (the database to replace)"),
) -> None:
    """Disaster recovery: restore a backup as the live database (old one kept). Use scripts/restore.sh."""
    import asyncio

    from sunowl.db.backup import BackupError, restore_backup
    from sunowl.db.engine import database_url

    if not yes:
        typer.echo("hata: canlı veritabanını değiştirir; servisleri durdurup --yes ile çalıştırın", err=True)
        raise typer.Exit(code=2)
    try:
        r = asyncio.run(restore_backup(database_url(url), file))
    except BackupError as e:
        typer.echo(f"hata: {e}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"{r.file} geri yüklendi ({r.seconds} s, {sum(r.restored_counts.values())} satır)")
    typer.echo(f"önceki veritabanı saklandı: {r.previous} (gerekmezse: DROP DATABASE {r.previous})")


@backup_app.command("watch")
def backup_watch(
    at: str = typer.Option("02:30", help="Local time (Europe/Istanbul) of the nightly backup"),
    out: Path = typer.Option(BACKUP_DIR, "--dir", help="Backup directory"),
    keep_daily: int = typer.Option(7),
    keep_weekly: int = typer.Option(4),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Nightly backup + restore check + retention (the compose `backup` service)."""
    import time
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from sunowl.db.backup import backup_status, next_run

    setup_logging(logging.INFO, "backup")
    log = logging.getLogger("sunowl.backup")
    tz = ZoneInfo("Europe/Istanbul")
    _heartbeat(url, "backup", info=lambda: backup_status(out, at))
    while True:
        due = next_run(datetime.now(UTC), at, tz)
        log.info("next backup at %s", due.isoformat())
        time.sleep(max(0.0, (due - datetime.now(UTC)).total_seconds()))
        try:
            _backup_once(url, out, keep_daily, keep_weekly, True)
        except Exception:
            log.exception("backup failed")


license_app = typer.Typer(
    help="Installation licence (D-085): vendor keys, issue, install, status.", no_args_is_help=True
)
app.add_typer(license_app, name="license")


@license_app.command("keygen")
def license_keygen(out: Path = typer.Option(..., help="Private key file to write (keep OUTSIDE the repo)")) -> None:
    """Vendor only: create a signing key pair; prints the public line for sunowl/core/license_keys.txt."""
    from sunowl.core.license import keygen

    if out.exists():
        typer.echo(f"hata: {out} zaten var", err=True)
        raise typer.Exit(code=1)
    pem, pub = keygen()
    out.touch(mode=0o600)
    out.write_bytes(pem)
    typer.echo(f"özel anahtar: {out} (gizli tutun, repoya koymayın)")
    typer.echo(f"license_keys.txt satırı: {pub}")


@license_app.command("issue")
def license_issue(
    key: Path = typer.Option(..., help="Vendor private key (PEM)"),
    licensee: str = typer.Option(..., help="Customer name"),
    max_mwp: float = typer.Option(..., help="Licensed installed capacity, MWp (DC)"),
    expires: str = typer.Option(..., help="Last valid day, YYYY-MM-DD"),
    license_id: str = typer.Option("", "--id", help="Licence id (default: generated)"),
    note: str = typer.Option("", help="Free text"),
) -> None:
    """Vendor only: print a signed licence text."""
    import secrets
    from datetime import UTC, date, datetime

    from sunowl.core.license import LicenseData, load_private, sign

    data = LicenseData(
        id=license_id or f"L-{secrets.token_hex(4)}",
        licensee=licensee,
        max_mwp=max_mwp,
        issued_at=datetime.now(UTC).date(),
        expires_at=date.fromisoformat(expires),
        note=note,
    )
    typer.echo(sign(data, load_private(key.read_bytes())))


@license_app.command("install")
def license_install(
    file: Path = typer.Argument(..., help="Licence text file ('-' = stdin)"),
    url: str | None = typer.Option(None, help="DB URL override"),
) -> None:
    """Install (or replace) the licence of this installation."""
    import sys

    from sunowl.db.license import install_license

    text = sys.stdin.read() if str(file) == "-" else file.read_text()

    async def fn(s):  # type: ignore[no-untyped-def]
        d = await install_license(s, text)
        return f"lisans kuruldu: {d.id} {d.licensee} {d.max_mwp:g} MWp, son gün {d.expires_at}"

    typer.echo(_org_run(fn, url))


@license_app.command("status")
def license_status_cmd(url: str | None = typer.Option(None, help="DB URL override")) -> None:
    """Licence state, capacity use and grace deadline."""
    from sunowl.db.license import license_status

    async def fn(s):  # type: ignore[no-untyped-def]
        st = await license_status(s)
        lic = st.license
        parts = [f"durum: {st.state.value}", f"kullanım: {st.usage_mwp:.3f} MWp"]
        if lic:
            parts += [f"lisans: {lic.id} {lic.licensee} {lic.max_mwp:g} MWp, son gün {lic.expires_at}"]
        if st.problems:
            parts.append("sorun: " + ", ".join(st.problems))
        if st.warnings:
            parts.append("uyarı: " + ", ".join(st.warnings))
        if st.grace_until:
            parts.append(f"ek süre sonu: {st.grace_until:%Y-%m-%d %H:%M} UTC")
        if st.error:
            parts.append(f"hata: {st.error}")
        return "\n".join(parts)

    typer.echo(_org_run(fn, url))


@app.callback()
def main() -> None:
    """SunOwl CLI."""


if __name__ == "__main__":
    app()
