# 02 — Okuma planlayıcısı

**Amaç:** Grup bazlı periyodik okuma ve tur süresi ölçümü.

**Yapılacaklar**
- fast/slow/static grupları config'ten periyotla; tur başına süre, istek sayısı, hata oranı ölçümü.
- Okunan bloklar codec'ten geçip `Reading(device_id, ts, values)` olarak bir async kanala verilir.
- Test: sim 35 cihaz, gecikme 40 ms → hızlı tur ≤ 15 sn.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Yazma/komut.
