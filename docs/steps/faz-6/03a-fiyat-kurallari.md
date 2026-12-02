# 03a — Fiyat kuralları (03-kural-motoru'nun ilk yarısı)

**Amaç:** PTF'ye göre setpoint kararı (saf mantık).

**Yapılacaklar**
- Kural tipleri: PTF ≤ eşik → ön ayar/%; PTF ≤ 0 → %0; çok kademeli eşikler; histerezis ve en az süre.
- Zaman planıyla birlikte çözüm: öncelik, eşitlikte daha sıkı setpoint.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Scheduler süreci ve komut tablosu (03b), UI.
