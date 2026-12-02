# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-3/01-web-iskelet
**Rapor sayacı:** 1/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-2-ara](reports/2026-12-02-faz-2-ara.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | aktif |
| 3 | Web arayüzü | 6 | bekliyor |
| 4 | Güvenli kontrol | 6 | bekliyor |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 2 — API

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-api-iskelet](steps/faz-2/01-api-iskelet.md) | tamam | b0685cc |
| [02-kimlik-rol](steps/faz-2/02-kimlik-rol.md) | tamam | 7a9cc19 |
| [03-okuma-uclari](steps/faz-2/03-okuma-uclari.md) | tamam | 9edd983 |
| [04-canli-akis](steps/faz-2/04-canli-akis.md) | tamam | a1f169f |
| [05-faz2-kapisi](steps/faz-2/05-faz2-kapisi.md) | tamam | 6cc03c2 |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### faz-2/05-faz2-kapisi — tamam (6cc03c2)
- Ne var: scripts/gate_faz2.py (run_gate, MATRIX, check_matrix, LiveProbe), tests/test_faz2_gate.py (yetki matrisi hızlı, küçük filo slow), evals/faz2_gate.json
- Sonuç: 71/71 yetki kontrolü; 350/350 cihaz canlı akışta, NOTIFY→istemci p95 1,04 sn (11 istemci); uçtan uca p95 2,96 sn
- Sonraki adımın kullanacağı: /auth/login çerezi, /sites, /sites/{id}/summary, /devices/{id}/series, /ws snapshot+delta
- Çalıştır: uv run python scripts/gate_faz2.py --json evals/faz2_gate.json
- Karar: D-040

### faz-2/04-canli-akis — tamam (a1f169f)
- Ne var: sunowl/api/live.py (LiveHub, Client, delta, summarize, /ws); health_store NOTIFY 'live'
- Sonraki adımın kullanacağı: ws `{"subscribe":[site_id]}` → `snapshot` / `delta` mesajları; app.state.live
- Çalıştır: uv run pytest -q tests/test_live.py
- Karar: D-039 (delta + 1 sn birleştirme, tek LISTEN bağlantısı)
- Açık/sorun: hub her itişte yeni asyncpg bağlantısı açar (havuz Faz 9 optimizasyonu olabilir)

### faz-2/03-okuma-uclari — tamam (9edd983)
- Ne var: sunowl/api/fleet.py: GET /sites, /sites/{id}/summary (power_w, energy_today_wh, online/offline/unknown, active_alarms, gateways up/down), /sites/{id}/devices, /devices/{id} (last_values, static_info), /devices/{id}/series?point&from&to&bucket, /events?site_id&device_id&kind&active&limit&before_id
- Sonraki adımın kullanacağı: SiteSummary/DeviceOut modelleri (canlı akış özetleri için), device_status.last_values
- Çalıştır: uv run pytest -q tests/test_api_fleet.py
- Karar: D-038
- Açık/sorun: saha özeti device_status.last_values'tan (anlık); günlük enerji UTC değil cihazın energy_day sayacından
