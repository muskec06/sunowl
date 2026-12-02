# Faz 0 — eski devir notları

### faz-0/01-iskelet — tamam (1652337)
- Ne var: pyproject.toml (uv, py3.12), sunowl/ + 10 alt paket, sunowl/cli.py (typer: sim/collect/api/bench 'henüz yok'), scripts/setup.sh (PG16 + sunowl_test), scripts/check.sh, CI, Dockerfile, deploy/docker-compose.yml
- Sonraki adımın kullanacağı: `sunowl.cli.app` (typer), test DB postgresql://sunowl:sunowl@localhost/sunowl_test
- Çalıştır: bash scripts/setup.sh && bash scripts/check.sh
- Karar: D-023 (ruff Türkçe karakter kuralları kapalı, check.sh)
- Açık/sorun: TimescaleDB apt'ta yok (uyarı ile devam, D-018)

### faz-0/02-alan-modeli — tamam (a6bf03f)
- Ne var: sunowl/core/models.py (Fleet, Org, Site, Gateway, Device, Presets, CurtailMode, GatewayProtocol; frozen, extra=forbid), sunowl/core/fleet.py (load_fleet, parse_fleet, FleetConfigError, sim_fleet, dump_fleet)
- Sonraki adımın kullanacağı: `load_fleet(path, known_profiles=None)` — None ise sunowl/drivers/profiles/*.yaml adları; örnek filo profil adı `abb_trio` (04'te bu adla dosya)
- Çalıştır: uv run pytest -q tests/test_fleet.py
- Karar: sim filosu GES0n → 127.0.0.1:15020+n; examples/fleet.example.yaml sim_fleet() çıktısıyla test ile eşit tutulur

### faz-0/03-cihaz-profili — tamam (ed1d833)
- Ne var: sunowl/drivers/profile.py (Profile, Block, Point, Capability.select, load_profile/load_profiles), codec.py (decode_point, encode_point, decode_block, resolve_step_value), points.py (normalize ad sözlüğü, check_point_name)
- Sonraki adımın kullanacağı: profiles/<id>.yaml, `transport.address_base: 1` (PLC adresleri), `default_fc: 4`; holding noktaları `fc: 3` (blok gerekmez); enum etiketleri YAML'da tırnaklı ("Off"/"On" bool olur)
- Çalıştır: uv run pytest -q tests/test_codec.py tests/test_profile.py
- Karar: D-024 (profil şeması, x_ öneki, varyantlar)
- Açık/sorun: 32-bit tamamı 0xFFFF → None her zaman; 16-bit için yalnız nan_values

### faz-0/04-abb-trio-profil — tamam (b57b7ad)
- Ne var: sunowl/drivers/profiles/abb_trio_gt05.yaml (5 blok, 81 nokta, 4 durum/alarm tablosu, 5 yetenek + legacy varyantlar), codec.identity_mismatches, tests/fixtures/abb_trio_dump.yaml
- Sonraki adımın kullanacağı: sim, profildeki noktaları `encode_point` ile register'a yazar; holding 300 heartbeat, 501/502/508/512/515, 180/181 davranışı
- Çalıştır: uv run pytest -q tests/test_abb_trio.py
- Karar: D-025 (CDAB, kWh→Wh, tablolar Aurora'dan)
- Açık/sorun: Not 6–9 tabloları ve reset_active_power geri okuması (512=100) PDF/pilotta doğrulanmalı; örnek filo profili artık abb_trio_gt05

### faz-0/05a-simulator-okuma — tamam (71fad16)
- Ne var: sunowl/sim/{clock (SimClock, ManualClock), physics, device (SimInverter.read/write/update, truth), gateway (SimGateway: seri hat kilidi, delay_ms, 0x0B, broadcast), fleet (SimFleet.start/stop/truth/write_truth)}; `sunowl sim` CLI
- Sonraki adımın kullanacağı: SimInverter.write (şimdilik yalnız saklar), `condition` (running/idle/remote_off/fault), `limit_pct`; SimGateway.delay_s/absent_timeout_s; profil `sim.holding_defaults`
- Çalıştır: uv run sunowl sim --sites 10 --inverters 35 --speed 60 --truth /tmp/truth.jsonl
- Karar: D-026 (kendi Modbus TCP sunucusu), D-027 (saf-fonksiyon fizik, profil sim: bölümü)
- Açık/sorun: rtu_over_tcp çerçeveleme sim'de yok (gerekirse 05b/Faz 1)

### faz-0/05b-simulator-kontrol — tamam (b09c7bf)
- Ne var: SimInverter kontrol (ramp 503×4 sn, dynamic timeout 504 dk → %100, 515/215 reset, 180 remote off → state 25, 181 alarm reset, ‰/% birimi, legacy 210/212), broadcast (slave 0), sunowl/sim/faults.py (FaultController.inject/clear/serve, send_command)
- Sonraki adımın kullanacağı: hata tipleri unresponsive|busy|alarm|underperform|gateway_down|slow_line; truth'ta `active_power_limit_pct`
- Çalıştır: uv run sunowl sim --sites 1 --inverters 2 & uv run sunowl sim-ctl '{"op":"inject","kind":"busy","gateway":"GES01-GW1","slave":11}'
- Karar: D-028
- Açık/sorun: dynamic timeout dolunca 508 register'ı yazılan değerde kalır (gerçek cihaz davranışı pilotta teyit)

### faz-0/06-eski-config-aktarim — tamam (0096865)
- Ne var: sunowl/core/legacy.py (import_legacy → ImportResult(fleet, warnings, errors)), `sunowl import-legacy <json> -o data/fleet.yaml [--site --host --org --nominal-kw]`, fixtures legacy_single/multi.json (192.0.2.x TEST-NET)
- Sonraki adımın kullanacağı: yok (07 sim filosu ile çalışır)
- Çalıştır: uv run sunowl import-legacy tests/fixtures/legacy_single.json -o /tmp/fleet.yaml
- Karar: D-029 (toleranslı format, hata varsa yazma yok)
- Açık/sorun: gerçek inverters.json ile Faz 10'da teyit; preset değerleri % varsayıldı


### faz-0/07-faz0-kapisi — tamam (6b028fe)
- Ne var: scripts/gate_faz0.py (profil tabanlı tek seferlik okuyucu: kimlik + hızlı bloklar, truth karşılaştırması), tests/test_faz0_gate.py (küçük filo hızlı, 10×35 slow), evals/faz0_gate.json
- Sonuç: 350/350 cihaz, 5250 değer truth ile eşleşti (CDAB f32 dahil), 1400 istek 5,9 sn, gateway başına eşzamanlılık 1
- Sonraki adımın kullanacağı: gate_faz0.read_gateway kalıbı (tek bağlantı/gateway, sıralı) → Faz 1 gateway worker
- Çalıştır: uv run python scripts/gate_faz0.py


## Faz 0 — Temel

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-iskelet](steps/faz-0/01-iskelet.md) | tamam | 1652337 |
| [02-alan-modeli](steps/faz-0/02-alan-modeli.md) | tamam | a6bf03f |
| [03-cihaz-profili](steps/faz-0/03-cihaz-profili.md) | tamam | ed1d833 |
| [04-abb-trio-profil](steps/faz-0/04-abb-trio-profil.md) | tamam | b57b7ad |
| [05a-simulator-okuma](steps/faz-0/05a-simulator-okuma.md) | tamam | 71fad16 |
| [05b-simulator-kontrol](steps/faz-0/05b-simulator-kontrol.md) | tamam | b09c7bf |
| [06-eski-config-aktarim](steps/faz-0/06-eski-config-aktarim.md) | tamam | 0096865 |
| [07-faz0-kapisi](steps/faz-0/07-faz0-kapisi.md) | tamam | 6b028fe |
