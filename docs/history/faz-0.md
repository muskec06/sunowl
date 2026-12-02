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
