# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-8/04-diger-inverterler
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-7-faz-sonu](reports/2026-12-02-faz-7-faz-sonu.md)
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
| 8 | Çok marka | 7 | aktif |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 8 — Çok marka

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-sunspec-surucu](steps/faz-8/01a-sunspec-surucu.md) | tamam | 95c4ffe |
| [01b-sunspec-sim](steps/faz-8/01b-sunspec-sim.md) | tamam | 0f31717 |
| [02-huawei](steps/faz-8/02-huawei.md) | tamam | 119dfd2 |
| [03-sungrow](steps/faz-8/03-sungrow.md) | tamam | 33dd163 |
| [04-diger-inverterler](steps/faz-8/04-diger-inverterler.md) | bekliyor | |
| [05-sayac-sensor](steps/faz-8/05-sayac-sensor.md) | bekliyor | |
| [06-faz8-kapisi](steps/faz-8/06-faz8-kapisi.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 03-sungrow — tamam (33dd163)
- Ne var: profiles/sungrow_sg_cx.yaml (9 MPPT, 18 string, FC04+FC03 kontrol bloğu), docs/vendors/sungrow.md; SimControl `limit_enable_value`, `connect_on/off`; ara rapor docs/reports/2026-12-02-faz-8-ara.md; değişmiş kararlar arşive taşındı
- Sonraki adımın kullanacağı: profil + `sim:` ipuçları kalıbı; test_sungrow.py şablonu
- Çalıştır: uv run pytest -q tests/test_sungrow.py
- Karar: D-075
- Açık/sorun: ofsetler pilotta doğrulanmalı; Sungrow kimlik register'ı (5000 cihaz tipi) modele göre değişir, kimlik kontrolü yok

### 02-huawei — tamam (119dfd2)
- Ne var: profiles/huawei_sun2000.yaml (FC03, ABCD, 20 string / 10 MPPT, 40125 sınır), docs/vendors/huawei-sun2000.md (SDongle/SmartLogger notları); `Strings.mppt` çok haneli ("10B"), `mppts()`; sim N MPPT, `sim.strings_always`, `SimControl.limit_scale`; web string ızgarası sayısal sıralı
- Sonraki adımın kullanacağı: aynı kalıp (profil YAML + sim ipuçları + test_huawei.py benzeri test)
- Çalıştır: uv run pytest -q tests/test_huawei.py
- Karar: D-074 (Huawei dinamik mod = yeniden yazma; güvenli mod inverter ayarı)
- Açık/sorun: register ofsetleri bellekten — pilotta doğrula; alarm bit tabloları ve uzaktan aç/kapa yok

### 01b-sunspec-sim — tamam (0f31717)
- Ne var: profiles/sunspec_sim.yaml (`sim_profile()` üretir; testte eşitlik), sim SimControl limit_pct/limit_sf/limit_enable/revert_s/connect, sim `_put` SF'li; executor güç okuması SF uygular; CLI `sunowl sunspec` (keşif → YAML, yalnız localhost)
- Sonraki adımın kullanacağı: yeni marka profili + gerekirse `SimControl` alanları; `sim_fleet(..., profile=...)`
- Çalıştır: uv run pytest -q tests/test_sunspec_sim.py
- Karar: D-073 (SunSpec profili bir kez keşfedilip YAML'a yazılır)
- Açık/sorun: 704 (700 serisi) ve 124 eşlenmedi; bench SunSpec ile ölçülmedi
