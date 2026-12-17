# ek/06 — EPİAŞ PTF canlı doğrulama

**Amaç:** faz-6/01b'deki EPİAŞ istemcisini gerçek hesapla (kullanıcının açtığı hesap) doğrulamak.

**Kapsam:**
- Hesap bilgileri yalnız ortam değişkeninden (`SUNOWL_EPIAS_USERNAME`, `SUNOWL_EPIAS_PASSWORD`); repoya, loga girmez.
- CAS girişi (TGT), bugün ve dün için 24 saatlik PTF, veritabanına yazma.
- Yarının fiyatı 14:00'ten önce istendiğinde EPİAŞ'ın 400 `(BUS)SEF1124` yanıtı → anlaşılır "henüz yayımlanmamış" mesajı.
- Hata gövdesi hesabın kullanıcı adını içerdiği için yalnız hata kodu kullanılır.

**Kapsam dışı:** fiyat kurallarının gerçek sahaya komut göndermesi (faz-10/05).

**Kabul:** canlı çekim 24/24 saat; test_epias yeşil; loglarda şifre/TGT yok.
