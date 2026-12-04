# ek/02 — Gateway/saha yazma kilidi (kullanıcı isteği, Faz 10/01 öncesi)

**Amaç:** Gerçek cihaza yanlışlıkla yazmayı kodla imkânsız kılmak.

**Yapılacaklar**
- fleet.yaml: saha ve gateway düzeyinde `writes: false|true` (varsayılan gerçek saha için `false`, sim için `true`); gateway değeri sahayı ezer.
- Sürücü katmanında red: kilitli gateway'de `write_register`/broadcast hiç gönderilmez, açık hata (`WritesLocked`); keepalive ve scheduler bu cihazları atlar.
- API/arayüz: kilitli hedefe komut oluşturulamaz (403, Türkçe mesaj); Kontrol ekranında kilit rozeti.
- Kilit değişikliği config sync'te audit kaydı.
- Testler: simülatörde kilitli gateway'e hiçbir FC06/FC16 gitmediği (sim yazma sayacı 0), komut reddi, keepalive atlaması.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Gerçek cihaza bağlanmak; rol/izin modelini değiştirmek.
