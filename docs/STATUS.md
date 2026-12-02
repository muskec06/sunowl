# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-1/04-yazici
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-0-faz-sonu](reports/2026-12-02-faz-0-faz-sonu.md)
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
| [04-yazici](steps/faz-1/04-yazici.md) | bekliyor | |
| [05-haberlesme-sagligi](steps/faz-1/05-haberlesme-sagligi.md) | bekliyor | |
| [06-faz1-kapisi](steps/faz-1/06-faz1-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/faz-0.md'ye)

### faz-1/03-veritabani-sema — tamam (9a6ff3a)
- Ne var: sunowl/db/schema.py (OrgRow…AuditRow, MEASUREMENT_COLUMNS), migrations 0001 (tablolar) + 0002 (Timescale isteğe bağlı), migrate.upgrade/downgrade, rollup.rollup(conn, org_id, device_ids, start, end, bucket) → RollupRow, sync.sync_fleet → SyncReport; CLI `sunowl db upgrade|downgrade`, `sunowl config sync`
- Sonraki adımın kullanacağı: MeasurementRow + MEASUREMENT_COLUMNS/INT_COLUMNS (kalan noktalar extra), DeviceStatusRow; `make_engine(url)`, `$SUNOWL_DATABASE_URL`; testlerde `db_url` fixture (geçici DB)
- Çalıştır: uv run sunowl db upgrade && uv run sunowl config sync --config examples/fleet.example.yaml
- Karar: D-032, D-033
- Açık/sorun: TimescaleDB konteynerde yok → Timescale rollup testi atlandı (plain date_bin yolu test edildi); 0002 Timescale'li ortamda hiç çalıştırılmadı

### faz-1/02-okuma-planlayici — tamam (8c14d89)
- Ne var: sunowl/collector/poller.py (GatewayPoller.run_round/start/stop, Reading, RoundStats, PollerMetrics, device_key), collector/service.py (Collector: workers+pollers, readings kuyruğu), models.Polling, `sunowl collect` (şimdilik yalnız tur istatistiği)
- Sonraki adımın kullanacağı: `Collector.readings: asyncio.Queue[Reading]` (device_id, ts UTC, group, values SI, errors)
- Çalıştır: uv run sunowl sim & uv run sunowl collect --config examples/fleet.example.yaml
- Ölçüm: 10×35, 40 ms sim + 20 ms ara bekleme → hızlı tur 4,4 sn (hedef ≤ 15)
- Karar: D-031

### faz-1/01-gateway-worker — tamam (01688d4)
- Ne var: sunowl/drivers/transport.py (PymodbusTransport, TransportError, ModbusException.no_response), sunowl/collector/worker.py (GatewayWorker.read/write/start/stop, Priority, DeviceHealth, DeviceOffline, GatewayUnavailable)
- Sonraki adımın kullanacağı: `await worker.read(slave, fc, protocol_addr, count, Priority.FAST)`; `worker.health[slave].status`; `worker.stats`
- Çalıştır: uv run pytest -q tests/test_worker.py
- Karar: D-030 (transport adaptörü, cihaz/gateway hatası ayrımı)
- Açık/sorun: timeout sonrası bağlantı açık tutulur (geç gelen cevap pymodbus tid ile ayıklanır); RTU-over-TCP sim'de test edilmedi
