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
