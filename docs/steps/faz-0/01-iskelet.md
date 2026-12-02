# 01 — İskelet

**Amaç:** Boş ama çalışan uv workspace, CLI ve web klasörü.

**Yapılacaklar**
- Kökte pyproject.toml (uv workspace), Python 3.12, ruff, pytest, pydantic v2 ayarları.
- Paketler: packages/core (alan modeli, config), packages/drivers, packages/sim, packages/collector, packages/api, packages/control, packages/alarms, packages/curtail, packages/analytics; apps/cli (`sunowl` komutu, typer). Kullanılmayanlarda yalnızca `__init__.py`.
- `sunowl sim|collect|api` alt komutları şimdilik 'henüz yok' desin.
- apps/web: yalnızca README (Faz 3'te kurulur). deploy/: boş docker-compose.yml iskeleti (postgres+timescale servisi).
- Duman testi: `sunowl --help`.

**Bitti sayılır:** `uv sync`, `uv run pytest -q`, `uv run ruff check` temiz; push.

**Kapsam dışı:** Modbus kodu, veritabanı şeması, web.
