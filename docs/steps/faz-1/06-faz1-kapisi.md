# 06 — Faz 1 kapısı

**Amaç:** Toplayıcının ölçeği taşıdığını ölçmek.

**Yapılacaklar**
- Kapı: sim 10×35, --speed 60 ile 24 saatlik gün; tüm sahalarda hızlı tur ≤ 15 sn (gerçek zaman eşdeğeri), veri kaybı 0, günlük enerji DB'den sim truth ile ±%0,5.
- `sunowl bench` (sim filo, sabit tohum): tur süresi p50/p95, hata oranı, veri kaybı, satır/sn → evals/bench_baseline.json. Sonraki fazlarda toplayıcı/DB değişiklikleri bu temelle karşılaştırılır; 2 koşu ortalaması.
- Faz kapanışı: STATUS/history, faz sonu raporu.

**Bitti sayılır:** Kapı raporu commit; push.

**Kapsam dışı:** Yeni özellik.
