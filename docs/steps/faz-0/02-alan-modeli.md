# 02 — Alan modeli ve filo config'i

**Amaç:** Org → saha → gateway → cihaz hiyerarşisi ve filo YAML'ı.

**Yapılacaklar**
- pydantic modelleri: Org, Site (ad, kod, tz, kurulu güç, curtail_mode: dynamic|permanent), Gateway (host, port, protocol: tcp|rtu_over_tcp, timeout, inter_request_delay_ms), Device (ad, slave_id, profile, tags, presets: high/med/low %, enabled, nominal_kw).
- data/fleet.yaml okuyucu + doğrulama: aynı gateway'de tekrar eden slave_id hata, preset 0–100, bilinmeyen profil hata.
- examples/fleet.example.yaml: sim filosu (10 saha × 35, slave düzeni 11–17, 21–27, 31–37, 41–47, 51–57; gerçek IP yok, 127.0.0.1:15020+n).
- Testler: geçerli/geçersiz örnekler.

**Bitti sayılır:** config yükleniyor, hatalar anlaşılır mesajla; testler yeşil; push.

**Kapsam dışı:** Veritabanı (Faz 1), eski JSON içe aktarma (06).
