# 01b — SunSpec simülatör cihazı ve toplayıcı entegrasyonu

**Amaç:** Simülatörde SunSpec inverter; toplayıcı onu keşfedip okusun, kontrol 123 üzerinden çalışsın.

**Yapılacaklar**
- Sim'e SunSpec cihaz (profil üzerinden, SF'li kodlama, 123 WMaxLimPct + RvrtTms davranışı).
- Fleet'te `profile: sunspec` → bağlantıda keşif, üretilen profil ile okuma; komut + geri okuma.
- Uçtan uca test: sim SunSpec cihaz → toplayıcı → normalize değerler; kısıtlama komutu doğrulanır.

**Bitti sayılır:** Sim testleri yeşil; push.

**Kapsam dışı:** Markaya özel ekler; 700 serisi (704).
