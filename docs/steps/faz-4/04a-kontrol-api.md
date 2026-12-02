# 04a — Kontrol API

**Amaç:** Komut oluşturma, onay ve takip uçları (04'ün API yarısı; bir oturuma sığması için bölündü).

**Yapılacaklar**
- API: POST /commands, POST /commands/preview (etkilenecek inverter sayısı ve kW), POST /commands/{id}/approve|reject|cancel, GET /commands (sayfalı), GET /commands/{id} (cihaz bazında sonuç), GET /curtailments; rol kontrolleri.

**Bitti sayılır:** API testleri (rol, org ayrımı, durum hataları); push.

**Kapsam dışı:** UI (04b), otomatik plan.
