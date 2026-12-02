# Faz 0 — eski devir notları

### faz-0/01-iskelet — tamam (1652337)
- Ne var: pyproject.toml (uv, py3.12), sunowl/ + 10 alt paket, sunowl/cli.py (typer: sim/collect/api/bench 'henüz yok'), scripts/setup.sh (PG16 + sunowl_test), scripts/check.sh, CI, Dockerfile, deploy/docker-compose.yml
- Sonraki adımın kullanacağı: `sunowl.cli.app` (typer), test DB postgresql://sunowl:sunowl@localhost/sunowl_test
- Çalıştır: bash scripts/setup.sh && bash scripts/check.sh
- Karar: D-023 (ruff Türkçe karakter kuralları kapalı, check.sh)
- Açık/sorun: TimescaleDB apt'ta yok (uyarı ile devam, D-018)
