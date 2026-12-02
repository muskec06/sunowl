# Eski devir notları

### faz-0/07-faz0-kapisi — tamam (6b028fe)
- Ne var: scripts/gate_faz0.py (profil tabanlı tek seferlik okuyucu: kimlik + hızlı bloklar, truth karşılaştırması), tests/test_faz0_gate.py (küçük filo hızlı, 10×35 slow), evals/faz0_gate.json
- Sonuç: 350/350 cihaz, 5250 değer truth ile eşleşti (CDAB f32 dahil), 1400 istek 5,9 sn, gateway başına eşzamanlılık 1
- Sonraki adımın kullanacağı: gate_faz0.read_gateway kalıbı (tek bağlantı/gateway, sıralı) → Faz 1 gateway worker
- Çalıştır: uv run python scripts/gate_faz0.py

### faz-1/01-gateway-worker — tamam (01688d4)
- Ne var: sunowl/drivers/transport.py (PymodbusTransport, TransportError, ModbusException.no_response), sunowl/collector/worker.py (GatewayWorker.read/write/start/stop, Priority, DeviceHealth, DeviceOffline, GatewayUnavailable)
- Sonraki adımın kullanacağı: `await worker.read(slave, fc, protocol_addr, count, Priority.FAST)`; `worker.health[slave].status`; `worker.stats`
- Çalıştır: uv run pytest -q tests/test_worker.py
- Karar: D-030 (transport adaptörü, cihaz/gateway hatası ayrımı)
- Açık/sorun: timeout sonrası bağlantı açık tutulur (geç gelen cevap pymodbus tid ile ayıklanır); RTU-over-TCP sim'de test edilmedi

### faz-1/02-okuma-planlayici — tamam (8c14d89)
- Ne var: sunowl/collector/poller.py (GatewayPoller.run_round/start/stop, Reading, RoundStats, PollerMetrics, device_key), collector/service.py (Collector: workers+pollers, readings kuyruğu), models.Polling, `sunowl collect` (şimdilik yalnız tur istatistiği)
- Sonraki adımın kullanacağı: `Collector.readings: asyncio.Queue[Reading]` (device_id, ts UTC, group, values SI, errors)
- Çalıştır: uv run sunowl sim & uv run sunowl collect --config examples/fleet.example.yaml
- Ölçüm: 10×35, 40 ms sim + 20 ms ara bekleme → hızlı tur 4,4 sn (hedef ≤ 15)
- Karar: D-031

### faz-1/03-veritabani-sema — tamam (9a6ff3a)
- Ne var: sunowl/db/schema.py (OrgRow…AuditRow, MEASUREMENT_COLUMNS), migrations 0001 (tablolar) + 0002 (Timescale isteğe bağlı), migrate.upgrade/downgrade, rollup.rollup(conn, org_id, device_ids, start, end, bucket) → RollupRow, sync.sync_fleet → SyncReport; CLI `sunowl db upgrade|downgrade`, `sunowl config sync`
- Sonraki adımın kullanacağı: MeasurementRow + MEASUREMENT_COLUMNS/INT_COLUMNS (kalan noktalar extra), DeviceStatusRow; `make_engine(url)`, `$SUNOWL_DATABASE_URL`; testlerde `db_url` fixture (geçici DB)
- Çalıştır: uv run sunowl db upgrade && uv run sunowl config sync --config examples/fleet.example.yaml
- Karar: D-032, D-033
- Açık/sorun: TimescaleDB konteynerde yok → Timescale rollup testi atlandı (plain date_bin yolu test edildi); 0002 Timescale'li ortamda hiç çalıştırılmadı

### faz-1/04-yazici — tamam (30e98ae)
- Ne var: sunowl/db/writer.py (MeasurementWriter.add/run/flush/close, WriterStats, NOTIFY 'live' {org, rows, devices}), `sunowl collect --db/--no-db --spool-dir`
- Sonraki adımın kullanacağı: device_status (status/last_seen/consecutive_failures/last_values/static_info), writer.stats.db_up, worker.health
- Çalıştır: uv run sunowl sim & uv run sunowl collect --config examples/fleet.example.yaml
- Test: DB 1 sn (hızlı) ve 60 sn (slow) kapalıyken kayıp yok; uçtan uca 350 cihaz online
- Karar: D-034
- Açık/sorun: device_status offline mantığı yazıcıda basit (3 ardışık hata); asıl sağlık 05'te worker.health'ten

### faz-1/05-haberlesme-sagligi — tamam (df8d601)
- Ne var: sunowl/collector/health.py (HealthMonitor.check → CommEvent, GatewayHealth p50/p95/hata/tur/son OK, DeviceComm), db/health_store.py (HealthStore.save), db/status.py, migration 0003 gateway_health; `sunowl collect` artık grup: `collect --config ...` ve `collect status`
- Sonraki adımın kullanacağı: gateway_health, device_status, events(kind='comm', code gateway_down|gateway_up|device_offline|device_online)
- Çalıştır: uv run sunowl collect status --org demo
- Karar: D-035 (cihaz durumunun tek kaynağı worker sağlığı)
- Açık/sorun: olaylar DB yokken bellekte (10k sınır) tutulur, süreç durursa kaybolur


### faz-1/06-faz1-kapisi — tamam (8a5e60f)
- Ne var: sunowl/bench.py (run_bench, average, compare), `sunowl bench [--start night --save-baseline]`, evals/faz1_gate.json, evals/bench_baseline.json
- Sonuç: 10×35, speed 60, 24 sa sim gün: hızlı tur p50 4,47 / maks 4,53 sn (≤15), 61 260 satır, kayıp 0, günlük enerji maks hata %0,014 (≤%0,5)
- Temel: p95 4,49 sn, hata 0, 40,9 satır/sn (2×120 sn)
- Çalıştır: uv run sunowl bench (temelle kıyaslar)
- Karar: D-036


## Faz 1 — Toplayıcı

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-gateway-worker](steps/faz-1/01-gateway-worker.md) | tamam | 01688d4 |
| [02-okuma-planlayici](steps/faz-1/02-okuma-planlayici.md) | tamam | 8c14d89 |
| [03-veritabani-sema](steps/faz-1/03-veritabani-sema.md) | tamam | 9a6ff3a |
| [04-yazici](steps/faz-1/04-yazici.md) | tamam | 30e98ae |
| [05-haberlesme-sagligi](steps/faz-1/05-haberlesme-sagligi.md) | tamam | df8d601 |
| [06-faz1-kapisi](steps/faz-1/06-faz1-kapisi.md) | tamam | 8a5e60f |
