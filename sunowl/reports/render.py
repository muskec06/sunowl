"""Site report rendering: HTML (also the PDF source, WeasyPrint) and Excel (openpyxl). Times are site-local."""

from __future__ import annotations

import io
from datetime import datetime
from html import escape
from typing import Any

from sunowl.reports.data import SiteReport, Totals

LABELS: dict[str, dict[str, str]] = {
    "tr": {
        "title_daily": "Günlük saha raporu",
        "title_monthly": "Aylık saha raporu",
        "title_range": "Saha raporu",
        "period": "Dönem",
        "generated": "Oluşturma",
        "summary": "Özet",
        "energy": "Enerji (kWh)",
        "specific": "Özgül verim (kWh/kW)",
        "loss": "Kısıtlama kaybı, tahmini (kWh)",
        "curtailed": "Kısıtlı süre (cihaz·saat)",
        "availability": "Kullanılabilirlik (%)",
        "alarms": "Alarmlar",
        "critical": "Kritik",
        "warning": "Uyarı",
        "info": "Bilgi",
        "days": "Günler",
        "day": "Gün",
        "devices": "İnverterler",
        "device": "İnverter",
        "perf": "Akran oranı",
        "weak": "Kronik düşük performans",
        "time": "Zaman",
        "severity": "Önem",
        "code": "Kod",
        "message": "Mesaj",
        "duration": "Süre (dk)",
        "open": "açık",
        "missing": "Hesaplanmamış günler",
        "export": "Şebekeye verilen, sayaç (kWh)",
        "irradiation": "Işınım, düzlem içi (kWh/m²)",
        "pr": "Performans oranı PR (%)",
        "import": "Şebekeden çekilen, sayaç (kWh)",
        "r_ind": "Endüktif reaktif / çekiş (%, sınır {lim:g})",
        "r_cap": "Kapasitif reaktif / çekiş (%, sınır {lim:g})",
        "none": "Yok",
        "note": "Enerji sayaç farkından; kısıtlama kaybı akranlara/tipik profile göre tahmindir. PR, sahada ışınım "
        "sensörü varsa verilir; inverterler için akran oranı kullanılır.",
    },
    "en": {
        "title_daily": "Daily site report",
        "title_monthly": "Monthly site report",
        "title_range": "Site report",
        "period": "Period",
        "generated": "Generated",
        "summary": "Summary",
        "energy": "Energy (kWh)",
        "specific": "Specific yield (kWh/kW)",
        "loss": "Curtailment loss, estimated (kWh)",
        "curtailed": "Curtailed time (device·h)",
        "availability": "Availability (%)",
        "alarms": "Alarms",
        "critical": "Critical",
        "warning": "Warning",
        "info": "Info",
        "days": "Days",
        "day": "Day",
        "devices": "Inverters",
        "device": "Inverter",
        "perf": "Peer ratio",
        "weak": "Chronic underperformance",
        "time": "Time",
        "severity": "Severity",
        "code": "Code",
        "message": "Message",
        "duration": "Duration (min)",
        "open": "open",
        "missing": "Days not computed",
        "export": "Exported, grid meter (kWh)",
        "irradiation": "Irradiation, plane of array (kWh/m²)",
        "pr": "Performance ratio PR (%)",
        "import": "Imported, grid meter (kWh)",
        "r_ind": "Inductive reactive / import (%, limit {lim:g})",
        "r_cap": "Capacitive reactive / import (%, limit {lim:g})",
        "none": "None",
        "note": "Energy from counter differences; curtailment loss is estimated from peers / the typical profile. "
        "PR is given when the site has an irradiance sensor; inverters are compared by peer ratio.",
    },
}


def num(v: float | None, digits: int, lang: str) -> str:
    if v is None:
        return "–"
    s = f"{v:,.{digits}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".") if lang == "tr" else s


def _ts(t: datetime) -> str:
    return t.strftime("%d.%m.%Y %H:%M")


def title(rep: SiteReport, lang: str = "tr") -> str:
    return f"{LABELS[lang]['title_' + rep.kind]} — {rep.site_code} — {rep.period}"


CSS = """
@page { size: A4; margin: 14mm 12mm; @bottom-right { content: counter(page) " / " counter(pages); font-size: 8pt; } }
body { font-family: "DejaVu Sans", sans-serif; font-size: 9pt; color: #222; }
h1 { font-size: 15pt; margin: 0 0 2mm; } h2 { font-size: 11pt; margin: 6mm 0 2mm; border-bottom: 1px solid #ccc; }
.meta { color: #666; margin-bottom: 4mm; }
table { border-collapse: collapse; width: 100%; } th, td { padding: 1mm 1.5mm; border-bottom: 1px solid #e3e3e3; }
th { text-align: left; background: #f3f3f3; } td.n, th.n { text-align: right; }
.kpi td { font-size: 11pt; } .weak { color: #a66f00; font-weight: bold; } .critical { color: #b00020; }
.note { color: #666; font-size: 8pt; margin-top: 6mm; }
"""


def reactive_rows(rep: SiteReport, labels: dict[str, str]) -> list[tuple[str, float, int]]:
    """(label, value, digits) for the reactive summary; empty without meter Q (ek/04a2, D-092)."""
    pct = rep.reactive_pct()
    if pct is None or rep.import_wh is None:
        return []
    ind_lim, cap_lim = rep.reactive_limits
    return [
        (labels["import"], rep.import_wh / 1000, 1),
        (labels["r_ind"].format(lim=ind_lim), pct[0], 1),
        (labels["r_cap"].format(lim=cap_lim), pct[1], 1),
    ]


def to_html(rep: SiteReport, lang: str = "tr") -> str:
    L = LABELS[lang]

    def n(v: float | None, d: int = 1) -> str:
        return num(v, d, lang)

    def totals_cells(t: Totals) -> str:
        return (
            f'<td class="n">{n(t.energy_kwh)}</td><td class="n">{n(t.loss_kwh)}</td>'
            f'<td class="n">{n(t.curtailed_h, 2)}</td><td class="n">{n(t.availability_pct, 1)}</td>'
        )

    head = (
        f'<th class="n">{L["energy"]}</th><th class="n">{L["loss"]}</th>'
        f'<th class="n">{L["curtailed"]}</th><th class="n">{L["availability"]}</th>'
    )
    parts = [
        f"<!doctype html><html lang='{lang}'><head><meta charset='utf-8'><title>{escape(title(rep, lang))}</title>"
        f"<style>{CSS}</style></head><body>",
        f"<h1>{escape(title(rep, lang))}</h1>",
        f"<div class='meta'>{escape(rep.site_name)} · {L['period']}: {rep.start:%d.%m.%Y} – {rep.end:%d.%m.%Y} "
        f"({escape(rep.tz)}) · {L['generated']}: {_ts(rep.generated_at)}</div>",
        f"<h2>{L['summary']}</h2><table class='kpi'>",
        f"<tr><th>{L['energy']}</th><td class='n'>{n(rep.total.energy_kwh)}</td></tr>",
        f"<tr><th>{L['specific']}</th><td class='n'>{n(rep.specific_yield, 2)}</td></tr>",
        *(
            [f"<tr><th>{L['export']}</th><td class='n'>{n(rep.export_wh / 1000)}</td></tr>"]
            if rep.export_wh is not None
            else []
        ),
        *(
            [f"<tr><th>{L['irradiation']}</th><td class='n'>{n(rep.irradiation_wh_m2 / 1000, 2)}</td></tr>"]
            if rep.irradiation_wh_m2 is not None
            else []
        ),
        *([f"<tr><th>{L['pr']}</th><td class='n'>{n(rep.pr * 100, 1)}</td></tr>"] if rep.pr is not None else []),
        *(f"<tr><th>{escape(k)}</th><td class='n'>{n(v, d)}</td></tr>" for k, v, d in reactive_rows(rep, L)),
        f"<tr><th>{L['loss']}</th><td class='n'>{n(rep.total.loss_kwh)}</td></tr>",
        f"<tr><th>{L['curtailed']}</th><td class='n'>{n(rep.total.curtailed_h, 2)}</td></tr>",
        f"<tr><th>{L['availability']}</th><td class='n'>{n(rep.total.availability_pct, 1)}</td></tr>",
        f"<tr><th>{L['alarms']}</th><td class='n'>"
        + " · ".join(f"{L[k]} {rep.alarm_counts.get(k, 0)}" for k in ("critical", "warning", "info"))
        + "</td></tr></table>",
    ]
    if rep.missing_days:
        parts.append(f"<p class='weak'>{L['missing']}: {', '.join(f'{d:%d.%m}' for d in rep.missing_days)}</p>")
    if len(rep.days) > 1:
        parts.append(f"<h2>{L['days']}</h2><table><tr><th>{L['day']}</th>{head}</tr>")
        parts += [f"<tr><td>{d:%d.%m.%Y}</td>{totals_cells(t)}</tr>" for d, t in sorted(rep.days.items())]
        parts.append("</table>")
    parts.append(f"<h2>{L['devices']}</h2><table><tr><th>{L['device']}</th>{head}<th class='n'>{L['perf']}</th></tr>")
    for dv in rep.devices:
        perf = "–" if dv.perf_index is None else f"%{n(dv.perf_index * 100, 1)}"
        cls = " class='weak'" if dv.weak else ""
        parts.append(f"<tr{cls}><td>{escape(dv.name)}</td>{totals_cells(dv.totals)}<td class='n'>{perf}</td></tr>")
    parts.append("</table>")
    weak = [d.name for d in rep.devices if d.weak]
    parts.append(f"<p><b>{L['weak']}:</b> {escape(', '.join(weak)) if weak else L['none']}</p>")
    parts.append(f"<h2>{L['alarms']}</h2>")
    if rep.alarms:
        parts.append(
            f"<table><tr><th>{L['time']}</th><th>{L['device']}</th><th>{L['severity']}</th>"
            f"<th>{L['message']}</th><th class='n'>{L['duration']}</th></tr>"
        )
        for a in rep.alarms:
            dur = L["open"] if a.duration_min is None else n(a.duration_min, 0)
            parts.append(
                f"<tr class='{escape(a.severity)}'><td>{_ts(a.ts)}</td><td>{escape(a.device)}</td>"
                f"<td>{L.get(a.severity, escape(a.severity))}</td><td>{escape(a.message or a.code)}</td>"
                f"<td class='n'>{dur}</td></tr>"
            )
        parts.append("</table>")
    else:
        parts.append(f"<p>{L['none']}</p>")
    parts.append(f"<p class='note'>{L['note']}</p></body></html>")
    return "".join(parts)


def to_pdf(rep: SiteReport, lang: str = "tr") -> bytes:
    import importlib

    weasyprint: Any = importlib.import_module("weasyprint")  # heavy and untyped: imported on demand
    pdf: bytes | None = weasyprint.HTML(string=to_html(rep, lang)).write_pdf()
    return pdf or b""


def to_xlsx(rep: SiteReport, lang: str = "tr") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    L = LABELS[lang]
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = L["summary"][:31]
    bold = Font(bold=True)
    rows: list[tuple[str, object]] = [
        (title(rep, lang), ""),
        (L["period"], f"{rep.start.isoformat()} – {rep.end.isoformat()} ({rep.tz})"),
        (L["generated"], rep.generated_at.replace(tzinfo=None)),
        (L["energy"], round(rep.total.energy_kwh, 3)),
        (L["specific"], None if rep.specific_yield is None else round(rep.specific_yield, 3)),
        *([(L["export"], round(rep.export_wh / 1000, 3))] if rep.export_wh is not None else []),
        *([(L["irradiation"], round(rep.irradiation_wh_m2 / 1000, 3))] if rep.irradiation_wh_m2 is not None else []),
        *([(L["pr"], round(rep.pr * 100, 2))] if rep.pr is not None else []),
        *((k, round(v, 3)) for k, v, _ in reactive_rows(rep, L)),
        (L["loss"], round(rep.total.loss_kwh, 3)),
        (L["curtailed"], rep.total.curtailed_h),
        (L["availability"], None if rep.total.availability_pct is None else round(rep.total.availability_pct, 2)),
        *((f"{L['alarms']} · {L[k]}", rep.alarm_counts.get(k, 0)) for k in ("critical", "warning", "info")),
        (L["weak"], ", ".join(d.name for d in rep.devices if d.weak) or L["none"]),
    ]
    for r in rows:
        ws.append(list(r))
    ws["A1"].font = bold
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 40
    head = [L["energy"], L["loss"], L["curtailed"], L["availability"]]

    def tot(t: Totals) -> list[object]:
        av = t.availability_pct
        return [round(t.energy_kwh, 3), round(t.loss_kwh, 3), t.curtailed_h, None if av is None else round(av, 2)]

    wd = wb.create_sheet(L["days"][:31])
    wd.append([L["day"], *head])
    for d, t in sorted(rep.days.items()):
        wd.append([d, *tot(t)])
        wd.cell(wd.max_row, 1).number_format = "yyyy-mm-dd"
    wv = wb.create_sheet(L["devices"][:31])
    wv.append([L["device"], *head, L["perf"], L["weak"]])
    for dv in rep.devices:
        perf = None if dv.perf_index is None else round(dv.perf_index, 4)
        wv.append([dv.name, *tot(dv.totals), perf, "x" if dv.weak else ""])
    wa = wb.create_sheet(L["alarms"][:31])
    wa.append([L["time"], L["device"], L["severity"], L["code"], L["message"], L["duration"]])
    for a in rep.alarms:
        dur = None if a.duration_min is None else round(a.duration_min, 1)
        wa.append([a.ts.replace(tzinfo=None), a.device, a.severity, a.code, a.message, dur])
        wa.cell(wa.max_row, 1).number_format = "yyyy-mm-dd hh:mm"
    for sheet in (wd, wv, wa):
        for c in sheet[1]:
            c.font = bold
        sheet.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
