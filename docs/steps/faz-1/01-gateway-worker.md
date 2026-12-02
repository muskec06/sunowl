# 01 — Gateway worker

**Amaç:** Gateway başına tek bağlantı, öncelikli istek kuyruğu.

**Yapılacaklar**
- asyncio worker: bağlan, yeniden bağlan (üstel geri çekilme), istek kuyruğu (öncelik: komut > hızlı > yavaş > statik), istekler arası bekleme, timeout.
- Cihaz başına durum: online/offline/unknown, ardışık hata sayacı; 3 hatada offline, offline cihaz daha seyrek denenir.
- Testler sim ile: gateway kapanıp açılınca toparlanma; bir cihaz cevapsızken diğerleri etkilenmiyor.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Veritabanı yazımı.
