# Eski devir notları

### 01-enerji — tamam (55eb5aa)
- Ne var: sunowl/analytics/energy.py (counter_energy, power_energy, site_day_stats, DayStats, Interval), analytics/rollup.py (rollup_day, Rollup.tick/run, days_to_refresh), api/analytics.py (GET /analytics/energy?start&end&group=day|month|total&site_id), keepalive.track_intervals; tablolar curtail_intervals, energy_daily (migration 0010); CLI `sunowl rollup [--day --days | --watch]`
- Sonraki adımın kullanacağı: energy_daily (energy_wh, curtail_loss_wh, curtailed_slots, production_slots, available_slots); site_day_stats'taki akran referansı performans için
- Çalıştır: uv run pytest -q tests/test_energy.py
- Karar: D-066
- Açık/sorun: rollup servisi docker-compose'da yok (scheduler/notify gibi; Faz 9); profil yedeği kısıtlı günleri de içerir (kaybı az tahmin edebilir)

### 02-performans — tamam (a31c5a0)
- Ne var: analytics/energy.py (DayStats.perf_yield/perf_ref/perf_index, PERF_MIN_*), analytics/performance.py (chronic, DevicePerf), GET /analytics/performance?end&days&threshold&site_id&flagged_only; migration 0011; web apps/web/src/analytics/ (AnalyticsPage, api.ts: useEnergy/usePerformance/monthRange), /analytics rotası + menü
- Sonuç: sim'de underperform 0,90 ve 0,93 verilen 2 inverter < 0,95, diğer 8'i > 0,95 (10 inverter, 1 gün)
- Sonraki adımın kullanacağı: chronic(rows) ; /analytics/energy?group=day|month|total (rapor verisi)
- Çalıştır: uv run pytest -q tests/test_performance.py ; pnpm -C apps/web exec vitest run src/analytics
- Karar: D-067
- Açık/sorun: kırpılma (DC/AC > 1) öğlen farkı gizler; omuz saatleri yakalıyor

### 03a-string-alarm — tamam (2acc459)
- Ne var: drivers/profile.py (Block.requires, Strings), abb_trio_gt05.yaml (comm_board/fuse_status/comm_inputs/fuse_strings blokları, strings:), collector/poller.py (GatewayPoller.known, koşullu blok), alarms/engine.py (_strings: string_open/string_low/fuse_board, SEEN_A), core AlarmPolicy.string_*; sim/device.py (fuse_board, used_strings, string_share, string_factor, fuse_status), sim/faults.py (kind string/fuse_status)
- Sonraki adımın kullanacağı: ölçümlerde string akımları extra'da (string1..10_current_a), profil strings.currents eşlemesi; alarm kodları string_open:<S>, string_low:<S>
- Çalıştır: uv run pytest -q tests/test_strings.py
- Karar: D-068
- Açık/sorun: bench yeniden ölçülmedi (slow turda board'lu cihaz başına +2 istek)

### 03b-string-izgarasi — tamam (d5c2939)
- Ne var: GET /profiles/{name}/strings (api/fleet.py); web device/strings.ts (stringGrid, openStringAlarms, eşikler motorla aynı), device/StringGrid.tsx, InverterPage'de MPPT × string ızgarası (board yoksa eski string listesi), hooks.useProfileStrings
- Sonraki adımın kullanacağı: rapor için alarm kodları string_open:/string_low: (events)
- Çalıştır: pnpm -C apps/web exec vitest run src/device
- Açık/sorun: saha sayfasında string alarm sayısı yapılmadı (alarm merkezinde kodla görünüyor); 0 A string yalnız açık alarm varsa "akım yok"

### 05-faz7-kapisi — tamam (250a39e)
- Ne var: scripts/gate_faz7.py (2 saha × 35, 24 Mart–30 Nisan sim, 5 dk ölçüm f32 sayaçla, enjekte: 5 zayıf, 1 kötü gün, sayaç sıfırlama, 2 s boşluk, 3 gün kısıtlama), evals/faz7_gate.json; analytics/performance.baselines + DevicePerf.baseline, analytics/queries.py (perf_rows, chronic_db)
- Sonuç: aylık enerji hatası GES01 %0,0000, GES02 %0,0001 (cihaz maks %0,003); 5/5 zayıf işaretli, yanlış pozitif 0, tek kötü gün 0,989, sağlam min 0,990; rollup 30 gün 13 sn
- Sonraki adımın kullanacağı: Faz 8 — profil/codec yapısı (Block.requires, Strings), energy_daily
- Çalıştır: uv run python scripts/gate_faz7.py --json evals/faz7_gate.json (~2 dk)
- Karar: D-071
- Açık/sorun: ilk günden zayıf inverter için DC kWp normalizasyonu yok

### 04b-rapor-eposta — tamam (e41ff0e)
- Ne var: sunowl/reports/delivery.py (ReportDelivery.queue/process/tick/run, due_periods, FakeMailer, Mailer), core ReportPolicy/ReportRecipients (Fleet.reports), report_deliveries (migration 0012), EmailChannel ekli gönderim (attachments), CLI `sunowl reports [--watch|--test]`; örnek yapılandırma fleet.example.yaml'da yorum olarak
- Sonraki adımın kullanacağı: build_site_report + to_* (kapı: aylık rapor vs sim truth); chronic() listesi
- Çalıştır: uv run pytest -q tests/test_report_delivery.py
- Karar: D-070
- Açık/sorun: gerçek SMTP yok (ertelendi, yalnız sahte posta ile test); rollup/reports servisleri compose'da yok (Faz 9)

### 04a-rapor-uretimi — tamam (c8caac4)
- Ne var: sunowl/reports/data.py (build_site_report, SiteReport, Totals, DeviceLine, AlarmLine), reports/render.py (to_html, to_pdf, to_xlsx, title, num, LABELS tr/en), api/reports.py (GET /reports/site/{id}), CLI `sunowl report GES01 --month 2026-04 --format pdf`; web analiz ekranında PDF/Excel bağlantıları; Dockerfile Pango + DejaVu
- Sonraki adımın kullanacağı: build_site_report(s, org, site_id, start, end) → to_pdf/to_xlsx(rep, lang) baytları; title(rep) e-posta konusu
- Çalıştır: uv run pytest -q tests/test_reports.py
- Karar: D-069
- Açık/sorun: WeasyPrint HarfBuzz-Subset uyarısı (PDF boyutu biraz büyük, işlev etkilenmez)

## Faz 7 — Analitik ve rapor

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-enerji](steps/faz-7/01-enerji.md) | tamam | 55eb5aa |
| [02-performans](steps/faz-7/02-performans.md) | tamam | a31c5a0 |
| [03a-string-alarm](steps/faz-7/03a-string-alarm.md) | tamam | 2acc459 |
| [03b-string-izgarasi](steps/faz-7/03b-string-izgarasi.md) | tamam | d5c2939 |
| [04a-rapor-uretimi](steps/faz-7/04a-rapor-uretimi.md) | tamam | c8caac4 |
| [04b-rapor-eposta](steps/faz-7/04b-rapor-eposta.md) | tamam | e41ff0e |
| [05-faz7-kapisi](steps/faz-7/05-faz7-kapisi.md) | tamam | 250a39e |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |
