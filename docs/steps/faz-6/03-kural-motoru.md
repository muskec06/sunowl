# 03 — Fiyat kural motoru

**Amaç:** PTF'ye göre setpoint kararı.

**Yapılacaklar**
- Kural tipleri: PTF < eşik → ön ayar; PTF ≤ 0 → %0; çok kademeli eşikler; histerezis ve en az süre; zaman planıyla çakışma önceliği.
- Scheduler süreci: planı komut tablosuna yazar (dynamic + keepalive).

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** UI.
