# 03 — Veritabanı şeması

**Amaç:** Postgres + Timescale şeması ve migration'lar.

**Yapılacaklar**
- Alembic; tablolar: orgs, sites, gateways, devices, users (Faz 2'de dolacak), measurements (hypertable: ts, device_id, nokta kolonları geniş tablo + extra jsonb), device_status, events, commands, audit_log.
- Continuous aggregate: 5 dk, 1 saat, 1 gün; sıkıştırma (7 gün sonra), saklama politikası config'ten.
- fleet.yaml → DB senkronu (`sunowl config sync`).
- Testler: testcontainers veya docker compose postgres ile migration up/down.

**Bitti sayılır:** Migration + sync testleri yeşil; push.

**Kapsam dışı:** API.
