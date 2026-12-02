# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-8/06-faz8-kapisi
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-8-ara](reports/2026-12-02-faz-8-ara.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73), Faz 6 (f1cab3d), Faz 7 (250a39e)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | tamam |
| 6 | Kısıtlama otomasyonu | 6 | tamam (01b ertelendi) |
| 7 | Analitik ve rapor | 7 | tamam |
| 8 | Çok marka | 8 | aktif |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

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
| [06-faz8-kapisi](steps/faz-8/06-faz8-kapisi.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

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

### 04-diger-inverterler — tamam (b48fbfb)
- Ne var: profiles/solis_3p.yaml, growatt_max.yaml (V1.24 0–124 haritası), goodwe_dt.yaml (yalnız izleme); docs/vendors/solis.md, growatt.md, goodwe.md; tests/test_vendor_misc.py (3 marka parametrik)
- Sonraki adımın kullanacağı: profil + `sim:` kalıbı; cihaz tipi alanı yok (05'te 'meter'/'weather' eklenecek)
- Çalıştır: uv run pytest -q tests/test_vendor_misc.py
- Karar: D-076 (Growatt yalnız kalıcı mod; GoodWe izleme)
- Açık/sorun: Growatt TL-X/TL3-X 3000+ haritası ayrı profil ister; tüm ofsetler pilotta doğrulanmalı
