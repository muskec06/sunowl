# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-7/04b-rapor-eposta
**Rapor sayacı:** 1/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-7-ara](reports/2026-12-02-faz-7-ara.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73), Faz 6 (f1cab3d)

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
| 7 | Analitik ve rapor | 7 | aktif |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 7 — Analitik ve rapor

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-enerji](steps/faz-7/01-enerji.md) | tamam | 55eb5aa |
| [02-performans](steps/faz-7/02-performans.md) | tamam | a31c5a0 |
| [03a-string-alarm](steps/faz-7/03a-string-alarm.md) | tamam | 2acc459 |
| [03b-string-izgarasi](steps/faz-7/03b-string-izgarasi.md) | tamam | d5c2939 |
| [04a-rapor-uretimi](steps/faz-7/04a-rapor-uretimi.md) | tamam | c8caac4 |
| [04b-rapor-eposta](steps/faz-7/04b-rapor-eposta.md) | bekliyor | |
| [05-faz7-kapisi](steps/faz-7/05-faz7-kapisi.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 04a-rapor-uretimi — tamam (c8caac4)
- Ne var: sunowl/reports/data.py (build_site_report, SiteReport, Totals, DeviceLine, AlarmLine), reports/render.py (to_html, to_pdf, to_xlsx, title, num, LABELS tr/en), api/reports.py (GET /reports/site/{id}), CLI `sunowl report GES01 --month 2026-04 --format pdf`; web analiz ekranında PDF/Excel bağlantıları; Dockerfile Pango + DejaVu
- Sonraki adımın kullanacağı: build_site_report(s, org, site_id, start, end) → to_pdf/to_xlsx(rep, lang) baytları; title(rep) e-posta konusu
- Çalıştır: uv run pytest -q tests/test_reports.py
- Karar: D-069
- Açık/sorun: WeasyPrint HarfBuzz-Subset uyarısı (PDF boyutu biraz büyük, işlev etkilenmez)

### 03b-string-izgarasi — tamam (d5c2939)
- Ne var: GET /profiles/{name}/strings (api/fleet.py); web device/strings.ts (stringGrid, openStringAlarms, eşikler motorla aynı), device/StringGrid.tsx, InverterPage'de MPPT × string ızgarası (board yoksa eski string listesi), hooks.useProfileStrings
- Sonraki adımın kullanacağı: rapor için alarm kodları string_open:/string_low: (events)
- Çalıştır: pnpm -C apps/web exec vitest run src/device
- Açık/sorun: saha sayfasında string alarm sayısı yapılmadı (alarm merkezinde kodla görünüyor); 0 A string yalnız açık alarm varsa "akım yok"

### 03a-string-alarm — tamam (2acc459)
- Ne var: drivers/profile.py (Block.requires, Strings), abb_trio_gt05.yaml (comm_board/fuse_status/comm_inputs/fuse_strings blokları, strings:), collector/poller.py (GatewayPoller.known, koşullu blok), alarms/engine.py (_strings: string_open/string_low/fuse_board, SEEN_A), core AlarmPolicy.string_*; sim/device.py (fuse_board, used_strings, string_share, string_factor, fuse_status), sim/faults.py (kind string/fuse_status)
- Sonraki adımın kullanacağı: ölçümlerde string akımları extra'da (string1..10_current_a), profil strings.currents eşlemesi; alarm kodları string_open:<S>, string_low:<S>
- Çalıştır: uv run pytest -q tests/test_strings.py
- Karar: D-068
- Açık/sorun: bench yeniden ölçülmedi (slow turda board'lu cihaz başına +2 istek)
