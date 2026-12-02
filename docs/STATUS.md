# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-0/06-eski-config-aktarim
**Rapor sayacı:** 2/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-0-ara](reports/2026-12-02-faz-0-ara.md)
**Tamamlanan fazlar:** yok

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | aktif |
| 1 | Toplayıcı | 6 | bekliyor |
| 2 | API | 5 | bekliyor |
| 3 | Web arayüzü | 6 | bekliyor |
| 4 | Güvenli kontrol | 6 | bekliyor |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 0 — Temel

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-iskelet](steps/faz-0/01-iskelet.md) | tamam | 1652337 |
| [02-alan-modeli](steps/faz-0/02-alan-modeli.md) | tamam | a6bf03f |
| [03-cihaz-profili](steps/faz-0/03-cihaz-profili.md) | tamam | ed1d833 |
| [04-abb-trio-profil](steps/faz-0/04-abb-trio-profil.md) | tamam | b57b7ad |
| [05a-simulator-okuma](steps/faz-0/05a-simulator-okuma.md) | tamam | 71fad16 |
| [05b-simulator-kontrol](steps/faz-0/05b-simulator-kontrol.md) | tamam | b09c7bf |
| [06-eski-config-aktarim](steps/faz-0/06-eski-config-aktarim.md) | bekliyor | |
| [07-faz0-kapisi](steps/faz-0/07-faz0-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/faz-0.md'ye)

### faz-0/05b-simulator-kontrol — tamam (b09c7bf)
- Ne var: SimInverter kontrol (ramp 503×4 sn, dynamic timeout 504 dk → %100, 515/215 reset, 180 remote off → state 25, 181 alarm reset, ‰/% birimi, legacy 210/212), broadcast (slave 0), sunowl/sim/faults.py (FaultController.inject/clear/serve, send_command)
- Sonraki adımın kullanacağı: hata tipleri unresponsive|busy|alarm|underperform|gateway_down|slow_line; truth'ta `active_power_limit_pct`
- Çalıştır: uv run sunowl sim --sites 1 --inverters 2 & uv run sunowl sim-ctl '{"op":"inject","kind":"busy","gateway":"GES01-GW1","slave":11}'
- Karar: D-028
- Açık/sorun: dynamic timeout dolunca 508 register'ı yazılan değerde kalır (gerçek cihaz davranışı pilotta teyit)

### faz-0/05a-simulator-okuma — tamam (71fad16)
- Ne var: sunowl/sim/{clock (SimClock, ManualClock), physics, device (SimInverter.read/write/update, truth), gateway (SimGateway: seri hat kilidi, delay_ms, 0x0B, broadcast), fleet (SimFleet.start/stop/truth/write_truth)}; `sunowl sim` CLI
- Sonraki adımın kullanacağı: SimInverter.write (şimdilik yalnız saklar), `condition` (running/idle/remote_off/fault), `limit_pct`; SimGateway.delay_s/absent_timeout_s; profil `sim.holding_defaults`
- Çalıştır: uv run sunowl sim --sites 10 --inverters 35 --speed 60 --truth /tmp/truth.jsonl
- Karar: D-026 (kendi Modbus TCP sunucusu), D-027 (saf-fonksiyon fizik, profil sim: bölümü)
- Açık/sorun: rtu_over_tcp çerçeveleme sim'de yok (gerekirse 05b/Faz 1)

### faz-0/04-abb-trio-profil — tamam (b57b7ad)
- Ne var: sunowl/drivers/profiles/abb_trio_gt05.yaml (5 blok, 81 nokta, 4 durum/alarm tablosu, 5 yetenek + legacy varyantlar), codec.identity_mismatches, tests/fixtures/abb_trio_dump.yaml
- Sonraki adımın kullanacağı: sim, profildeki noktaları `encode_point` ile register'a yazar; holding 300 heartbeat, 501/502/508/512/515, 180/181 davranışı
- Çalıştır: uv run pytest -q tests/test_abb_trio.py
- Karar: D-025 (CDAB, kWh→Wh, tablolar Aurora'dan)
- Açık/sorun: Not 6–9 tabloları ve reset_active_power geri okuması (512=100) PDF/pilotta doğrulanmalı; örnek filo profili artık abb_trio_gt05
