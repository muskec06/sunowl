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
