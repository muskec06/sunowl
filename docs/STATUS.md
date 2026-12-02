# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-2/01-api-iskelet
**Rapor sayacı:** 2/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-1-ara](reports/2026-12-02-faz-1-ara.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | aktif |
| 2 | API | 5 | bekliyor |
| 3 | Web arayüzü | 6 | bekliyor |
| 4 | Güvenli kontrol | 6 | bekliyor |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 1 — Toplayıcı

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-gateway-worker](steps/faz-1/01-gateway-worker.md) | tamam | 01688d4 |
| [02-okuma-planlayici](steps/faz-1/02-okuma-planlayici.md) | tamam | 8c14d89 |
| [03-veritabani-sema](steps/faz-1/03-veritabani-sema.md) | tamam | 9a6ff3a |
| [04-yazici](steps/faz-1/04-yazici.md) | tamam | 30e98ae |
| [05-haberlesme-sagligi](steps/faz-1/05-haberlesme-sagligi.md) | tamam | df8d601 |
| [06-faz1-kapisi](steps/faz-1/06-faz1-kapisi.md) | tamam | 8a5e60f |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/faz-0.md'ye)

### faz-1/06-faz1-kapisi — tamam (8a5e60f)
- Ne var: sunowl/bench.py (run_bench, average, compare), `sunowl bench [--start night --save-baseline]`, evals/faz1_gate.json, evals/bench_baseline.json
- Sonuç: 10×35, speed 60, 24 sa sim gün: hızlı tur p50 4,47 / maks 4,53 sn (≤15), 61 260 satır, kayıp 0, günlük enerji maks hata %0,014 (≤%0,5)
- Temel: p95 4,49 sn, hata 0, 40,9 satır/sn (2×120 sn)
- Çalıştır: uv run sunowl bench (temelle kıyaslar)
- Karar: D-036

### faz-1/05-haberlesme-sagligi — tamam (df8d601)
- Ne var: sunowl/collector/health.py (HealthMonitor.check → CommEvent, GatewayHealth p50/p95/hata/tur/son OK, DeviceComm), db/health_store.py (HealthStore.save), db/status.py, migration 0003 gateway_health; `sunowl collect` artık grup: `collect --config ...` ve `collect status`
- Sonraki adımın kullanacağı: gateway_health, device_status, events(kind='comm', code gateway_down|gateway_up|device_offline|device_online)
- Çalıştır: uv run sunowl collect status --org demo
- Karar: D-035 (cihaz durumunun tek kaynağı worker sağlığı)
- Açık/sorun: olaylar DB yokken bellekte (10k sınır) tutulur, süreç durursa kaybolur

### faz-1/04-yazici — tamam (30e98ae)
- Ne var: sunowl/db/writer.py (MeasurementWriter.add/run/flush/close, WriterStats, NOTIFY 'live' {org, rows, devices}), `sunowl collect --db/--no-db --spool-dir`
- Sonraki adımın kullanacağı: device_status (status/last_seen/consecutive_failures/last_values/static_info), writer.stats.db_up, worker.health
- Çalıştır: uv run sunowl sim & uv run sunowl collect --config examples/fleet.example.yaml
- Test: DB 1 sn (hızlı) ve 60 sn (slow) kapalıyken kayıp yok; uçtan uca 350 cihaz online
- Karar: D-034
- Açık/sorun: device_status offline mantığı yazıcıda basit (3 ardışık hata); asıl sağlık 05'te worker.health'ten
