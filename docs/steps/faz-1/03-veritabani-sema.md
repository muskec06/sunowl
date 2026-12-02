# 03 — Veritabanı şeması

**Amaç:** Postgres + Timescale şeması ve migration'lar.

**Yapılacaklar**
- Alembic; tablolar: orgs, sites, gateways, devices, users (Faz 2'de dolacak), measurements (hypertable: ts, device_id, nokta kolonları geniş tablo + extra jsonb), device_status, events, commands, audit_log.
- TimescaleDB isteğe bağlı (D-018): uzantı varsa hypertable + continuous aggregate (5 dk, 1 saat, 1 gün) + sıkıştırma (7 gün) + saklama; yoksa düz tablo ve `date_bin` ile aynı arayüzü veren sorgular (`sunowl/db/rollup.py`). Üst katmanlar farkı bilmez.
- fleet.yaml → DB senkronu (`sunowl config sync`).
- Testler scripts/setup.sh'in kurduğu yerel PostgreSQL'de (Docker yok): migration up/down; her iki yol (Timescale var/yok) için rollup testi, Timescale yoksa o testler atlanır ve atlandığı devir notuna yazılır.

**Bitti sayılır:** Migration + sync testleri yeşil; push.

**Kapsam dışı:** API.
