# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-7/03b-string-izgarasi
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-6-faz-sonu](reports/2026-12-02-faz-6-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73), Faz 6 (f1cab3d)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | tamam |
| 6 | Kısıtlama otomasyonu | 6 | tamam (01b ertelendi) |
| 7 | Analitik ve rapor | 6 | aktif |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 7 — Analitik ve rapor

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-enerji](steps/faz-7/01-enerji.md) | tamam | 55eb5aa |
| [02-performans](steps/faz-7/02-performans.md) | tamam | a31c5a0 |
| [03a-string-alarm](steps/faz-7/03a-string-alarm.md) | tamam | 2acc459 |
| [03b-string-izgarasi](steps/faz-7/03b-string-izgarasi.md) | bekliyor | |
| [04-raporlar](steps/faz-7/04-raporlar.md) | bekliyor | |
| [05-faz7-kapisi](steps/faz-7/05-faz7-kapisi.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 03a-string-alarm — tamam (2acc459)
- Ne var: drivers/profile.py (Block.requires, Strings), abb_trio_gt05.yaml (comm_board/fuse_status/comm_inputs/fuse_strings blokları, strings:), collector/poller.py (GatewayPoller.known, koşullu blok), alarms/engine.py (_strings: string_open/string_low/fuse_board, SEEN_A), core AlarmPolicy.string_*; sim/device.py (fuse_board, used_strings, string_share, string_factor, fuse_status), sim/faults.py (kind string/fuse_status)
- Sonraki adımın kullanacağı: ölçümlerde string akımları extra'da (string1..10_current_a), profil strings.currents eşlemesi; alarm kodları string_open:<S>, string_low:<S>
- Çalıştır: uv run pytest -q tests/test_strings.py
- Karar: D-068
- Açık/sorun: bench yeniden ölçülmedi (slow turda board'lu cihaz başına +2 istek)

### 02-performans — tamam (a31c5a0)
- Ne var: analytics/energy.py (DayStats.perf_yield/perf_ref/perf_index, PERF_MIN_*), analytics/performance.py (chronic, DevicePerf), GET /analytics/performance?end&days&threshold&site_id&flagged_only; migration 0011; web apps/web/src/analytics/ (AnalyticsPage, api.ts: useEnergy/usePerformance/monthRange), /analytics rotası + menü
- Sonuç: sim'de underperform 0,90 ve 0,93 verilen 2 inverter < 0,95, diğer 8'i > 0,95 (10 inverter, 1 gün)
- Sonraki adımın kullanacağı: chronic(rows) ; /analytics/energy?group=day|month|total (rapor verisi)
- Çalıştır: uv run pytest -q tests/test_performance.py ; pnpm -C apps/web exec vitest run src/analytics
- Karar: D-067
- Açık/sorun: kırpılma (DC/AC > 1) öğlen farkı gizler; omuz saatleri yakalıyor

### 01-enerji — tamam (55eb5aa)
- Ne var: sunowl/analytics/energy.py (counter_energy, power_energy, site_day_stats, DayStats, Interval), analytics/rollup.py (rollup_day, Rollup.tick/run, days_to_refresh), api/analytics.py (GET /analytics/energy?start&end&group=day|month|total&site_id), keepalive.track_intervals; tablolar curtail_intervals, energy_daily (migration 0010); CLI `sunowl rollup [--day --days | --watch]`
- Sonraki adımın kullanacağı: energy_daily (energy_wh, curtail_loss_wh, curtailed_slots, production_slots, available_slots); site_day_stats'taki akran referansı performans için
- Çalıştır: uv run pytest -q tests/test_energy.py
- Karar: D-066
- Açık/sorun: rollup servisi docker-compose'da yok (scheduler/notify gibi; Faz 9); profil yedeği kısıtlı günleri de içerir (kaybı az tahmin edebilir)
