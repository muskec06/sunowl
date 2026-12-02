# 06 — Eski inverters.json içe aktarma

**Amaç:** Sahadaki mevcut JSON'dan fleet.yaml üretmek.

**Yapılacaklar**
- `sunowl import-legacy <inverters.json> -o data/fleet.yaml`: tek/çoklu gateway formatları, power_high/med/low → presets, tags korunur, profil abb_trio_gt05.
- Eksik power_med için 50 varsayılanı ve uyarı listesi; tekrar eden slave_id raporu.
- Testler: tests/fixtures/legacy_single.json ve legacy_multi.json (sentetik, gerçek IP yok).

**Bitti sayılır:** İçe aktarma + doğrulama testleri yeşil; push.

**Kapsam dışı:** Gerçek dosyanın kendisi (kullanıcı Faz 10'da verir).
