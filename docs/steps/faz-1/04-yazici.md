# 04 — Ölçüm yazıcısı

**Amaç:** Okumaların toplu ve kayıpsız yazılması.

**Yapılacaklar**
- Toplu INSERT (COPY) her 2 sn veya 500 satır; DB yoksa bellekte sınırlı tampon + disk tamponu, geri gelince boşalt.
- device_status güncellemesi ve NOTIFY 'live' (canlı akış için özet).
- Test: DB 60 sn kapalıyken kayıp yok.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** API/web.
