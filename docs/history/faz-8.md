# Eski devir notları

### 01a-sunspec-surucu — tamam (95c4ffe)
- Ne var: drivers/sunspec.py (discover, build_profile, discover_profile, ModelRef, model_points); profile `Point.scale_sf`; codec `apply_sf`, `decode_block(..., known)`, `encode_point(..., sf)`; poller SF'leri `known`'da tutar
- Sonraki adımın kullanacağı: `await discover_profile(read)` → Profile (FC03, address_base 0, id `sunspec_<modeller>`); sim için `encode_point(p, v, order, sf)`
- Çalıştır: uv run pytest -q tests/test_sunspec.py
- Karar: D-072 (profil keşiften; SF her okumada; 123 ile kısıtlama, RvrtTms 600 s)
- Açık/sorun: model ofsetleri bellekten (SunSpec referansı) — pilotta gerçek haritayla doğrula; 124 ve 704 eşlenmedi

### 01b-sunspec-sim — tamam (0f31717)
- Ne var: profiles/sunspec_sim.yaml (`sim_profile()` üretir; testte eşitlik), sim SimControl limit_pct/limit_sf/limit_enable/revert_s/connect, sim `_put` SF'li; executor güç okuması SF uygular; CLI `sunowl sunspec` (keşif → YAML, yalnız localhost)
- Sonraki adımın kullanacağı: yeni marka profili + gerekirse `SimControl` alanları; `sim_fleet(..., profile=...)`
- Çalıştır: uv run pytest -q tests/test_sunspec_sim.py
- Karar: D-073 (SunSpec profili bir kez keşfedilip YAML'a yazılır)
- Açık/sorun: 704 (700 serisi) ve 124 eşlenmedi; bench SunSpec ile ölçülmedi

### 02-huawei — tamam (119dfd2)
- Ne var: profiles/huawei_sun2000.yaml (FC03, ABCD, 20 string / 10 MPPT, 40125 sınır), docs/vendors/huawei-sun2000.md (SDongle/SmartLogger notları); `Strings.mppt` çok haneli ("10B"), `mppts()`; sim N MPPT, `sim.strings_always`, `SimControl.limit_scale`; web string ızgarası sayısal sıralı
- Sonraki adımın kullanacağı: aynı kalıp (profil YAML + sim ipuçları + test_huawei.py benzeri test)
- Çalıştır: uv run pytest -q tests/test_huawei.py
- Karar: D-074 (Huawei dinamik mod = yeniden yazma; güvenli mod inverter ayarı)
- Açık/sorun: register ofsetleri bellekten — pilotta doğrula; alarm bit tabloları ve uzaktan aç/kapa yok

### 03-sungrow — tamam (33dd163)
- Ne var: profiles/sungrow_sg_cx.yaml (9 MPPT, 18 string, FC04+FC03 kontrol bloğu), docs/vendors/sungrow.md; SimControl `limit_enable_value`, `connect_on/off`; ara rapor docs/reports/2026-12-02-faz-8-ara.md; değişmiş kararlar arşive taşındı
- Sonraki adımın kullanacağı: profil + `sim:` ipuçları kalıbı; test_sungrow.py şablonu
- Çalıştır: uv run pytest -q tests/test_sungrow.py
- Karar: D-075
- Açık/sorun: ofsetler pilotta doğrulanmalı; Sungrow kimlik register'ı (5000 cihaz tipi) modele göre değişir, kimlik kontrolü yok

### 04-diger-inverterler — tamam (b48fbfb)
- Ne var: profiles/solis_3p.yaml, growatt_max.yaml (V1.24 0–124 haritası), goodwe_dt.yaml (yalnız izleme); docs/vendors/solis.md, growatt.md, goodwe.md; tests/test_vendor_misc.py (3 marka parametrik)
- Sonraki adımın kullanacağı: profil + `sim:` kalıbı; cihaz tipi alanı yok (05'te 'meter'/'weather' eklenecek)
- Çalıştır: uv run pytest -q tests/test_vendor_misc.py
- Karar: D-076 (Growatt yalnız kalıcı mod; GoodWe izleme)
- Açık/sorun: Growatt TL-X/TL3-X 3000+ haritası ayrı profil ister; tüm ofsetler pilotta doğrulanmalı
