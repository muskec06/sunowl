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

## Faz 8 — Çok marka

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-sunspec-surucu](steps/faz-8/01a-sunspec-surucu.md) | tamam | 95c4ffe |
| [01b-sunspec-sim](steps/faz-8/01b-sunspec-sim.md) | tamam | 0f31717 |
| [02-huawei](steps/faz-8/02-huawei.md) | tamam | 119dfd2 |
| [03-sungrow](steps/faz-8/03-sungrow.md) | tamam | 33dd163 |
| [04-diger-inverterler](steps/faz-8/04-diger-inverterler.md) | tamam | b48fbfb |
| [05a-sayac-sensor-surucu](steps/faz-8/05a-sayac-sensor-surucu.md) | tamam | 9ad9738 |
| [05b-saha-cikis-pr](steps/faz-8/05b-saha-cikis-pr.md) | tamam | ed93bfb |
| [06-faz8-kapisi](steps/faz-8/06-faz8-kapisi.md) | tamam | e829502 |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

### 06-faz8-kapisi — tamam (e829502)
- Ne var: scripts/gate_faz8.py (karışık saha: 7 marka + sayaç + sensör, sim/collect/api süreçleri), evals/faz8_gate.json (13/13), docs/reports/2026-12-02-faz-8-faz-sonu.md
- Sonraki adımın kullanacağı: `mixed_fleet()` (gate_faz8) karışık sim sahası örneği
- Çalıştır: uv run python scripts/gate_faz8.py --json evals/faz8_gate.json (~2 dk)
- Karar: D-079 (karışık hatta broadcast yok)
- Açık/sorun: alarm gece testi gerçek saatle (sim saatinde değil); analitikte PR sütunu yok

### 05b-saha-cikis-pr — tamam (ed93bfb)
- Ne var: analytics/site.py (`site_day`, `store_site_day`, `performance_ratio`), `SiteDailyRow` + `sites.dc_kwp` (0014), rollup site satırı; GET /analytics/sites; site özeti `export_w`/`irradiance_w_m2`; rapor PR/ihracat/ışınım; canlı akışta `kind`, web saha toplamı yalnız inverter + "Saha çıkışı" KPI
- Sonraki adımın kullanacağı: `sim_fleet(n, m, meter=..., sensor=...)`, /analytics/sites, `SiteReport.pr`
- Çalıştır: uv run pytest -q tests/test_site_pr.py
- Karar: D-078 (site_daily, PR tanımı)
- Açık/sorun: analitik ekranında PR sütunu yok (yalnız API + rapor); sıcaklık düzeltmeli PR kapsam dışı

### 05a-sayac-sensor-surucu — tamam (9ad9738)
- Ne var: profiles/janitza_umg.yaml, entes_mpr.yaml (ofsetler doğrulanmadı), irradiance_sensor.yaml; `Meta.kind`, `Device.kind`, `DeviceRow.kind` (0013); sim `SimMeter`/`SimSensor` (`extra_truth` kancası), `sim_fleet(meter=, sensor=)` slave 200/201; yeni noktalar energy_export_wh/energy_import_wh/irradiance_w_m2/temp_module_c/wind_speed_m_s
- Sonraki adımın kullanacağı: `DeviceRow.kind`, ölçümlerde sayaç `ac_power_w`/`energy_export_wh`, sensör `irradiance_w_m2` (extra JSONB)
- Çalıştır: uv run pytest -q tests/test_meter_sensor.py
- Karar: D-077 (cihaz türü; tüketiciler yalnız inverter; sayaç işareti)
- Açık/sorun: web cihaz listeleri sayaç/sensörü inverter gibi gösterir (05b)
