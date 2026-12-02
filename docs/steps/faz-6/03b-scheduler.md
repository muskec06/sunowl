# 03b — Scheduler süreci (03-kural-motoru'nun ikinci yarısı)

**Amaç:** Planı komut tablosuna yazmak.

**Yapılacaklar**
- Kuralların saklanması (zaman planı + fiyat kuralları; org bazında, admin düzenler, audit).
- Scheduler süreci: fiyatları ve kuralları okur, build_plan ile planı üretir, setpoint değişiminde komut tablosuna
  dynamic + keepalive komutu yazar (saha bazında otomatik mod anahtarı kapalıysa yazmaz); plan bitince %100.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** UI.
