# 01 — İskelet

**Amaç:** Boş ama çalışan tek paket, CLI, kurulum betiği ve CI.

**Yapılacaklar**
- Kökte tek `pyproject.toml` (uv, workspace yok), Python 3.12, ruff, pytest (`slow` işareti), pyright (strict: sunowl/drivers, collector, control).
- Tek paket `sunowl/`, alt paketler: core, drivers (+profiles/), sim, collector, api, control, alarms, curtail, analytics, db; `sunowl/cli.py` (`sunowl` komutu, typer). Kullanılmayanlarda yalnızca `__init__.py`.
- `sunowl sim|collect|api|bench` alt komutları şimdilik 'henüz yok' desin.
- `scripts/setup.sh`: geçici konteynerde her oturum başında çalışır (idempotent): uv sync; apt ile PostgreSQL kurup başlatır, test veritabanı/kullanıcısı açar; TimescaleDB paketini dener, kurulamazsa uyarıp devam eder (D-018). Çıktı en fazla 10 satır, ayrıntı /tmp/setup.log.
- `.github/workflows/ci.yml`: push'ta hızlı testler + ruff + pyright; gecelik `-m slow`. (Private repoda Actions kotası yoksa çalışmayabilir; 'main yeşil' kuralı yerel teste dayanır.)
- apps/web: yalnızca README (Faz 3). deploy/: docker-compose.yml iskeleti. Dockerfile (test hedefi).
- Duman testi: `sunowl --help`.

**Bitti sayılır:** `bash scripts/setup.sh`, `uv run pytest -q`, ruff, pyright temiz; push.

**Kapsam dışı:** Modbus kodu, veritabanı şeması, web.
