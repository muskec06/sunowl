# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-4/01
**Rapor sayacı:** 2/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-3-ara](reports/2026-12-02-faz-3-ara.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | aktif |
| 4 | Güvenli kontrol | 6 | bekliyor |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 3 — Web arayüzü

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-web-iskelet](steps/faz-3/01-web-iskelet.md) | tamam | 5907f8b |
| [02-filo-genel-bakis](steps/faz-3/02-filo-genel-bakis.md) | tamam | d7b2710 |
| [03-saha-ekrani](steps/faz-3/03-saha-ekrani.md) | tamam | bac568e |
| [04-inverter-ekrani](steps/faz-3/04-inverter-ekrani.md) | tamam | 1419c75 |
| [05-grafikler](steps/faz-3/05-grafikler.md) | tamam | 1a6a353 |
| [06-faz3-kapisi](steps/faz-3/06-faz3-kapisi.md) | tamam | c7a1ae9 |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### faz-3/06-faz3-kapisi — tamam (c7a1ae9)
- Ne var: scripts/gate_faz3.py (süreçleri başlatır, duman + Lighthouse), apps/web/e2e/smoke.cjs, evals/faz3_gate.json, docs/screens/01–07*.png; router'da tembel yüklenen Site/Inverter/Charts sayfaları
- Sonuç: duman testi 6/6 adım hatasız; FCP giriş 88 ms, filo 52 ms; Lighthouse mobil 93 (FCP 1,52 sn), masaüstü 100
- Sonraki adımın kullanacağı: komut uçları için /devices/{id}/setpoint (hedef=commands), InverterPage setpoint paneli
- Çalıştır: uv run python scripts/gate_faz3.py --json evals/faz3_gate.json
- Karar: D-047

### faz-3/05-grafikler — tamam (1a6a353)
- Ne var: web src/history (ChartsPage + parseSearch, csv.toCsv/downloadText, types), components/time (zonedMidnight, rangeFor, shiftDate, localDate), /charts rotası (validateSearch), menüde "Grafikler", inverter ekranında grafik bağlantısı
- Sonraki adımın kullanacağı: duman akışı giriş → / → /sites/1 → /devices/<id> → /charts?site=1&devices=<id>
- Çalıştır: sim + collect + api + pnpm dev → /charts
- Karar: D-046

### faz-3/04-inverter-ekrani — tamam (1419c75)
- Ne var: API /devices/{id}/setpoint (SetpointOut), /profiles/{ad}/enums; web src/device (InverterPage, points: unitOf/formatPoint/dcInputs/stringInputs, hooks useDevice/useSetpoint/useDeviceEvents/useProfileEnums)
- Sonraki adımın kullanacağı: `formatPoint(name, value, fmt, enums)`, `/devices/{id}/series` (henüz grafik yok → 05), `<EChart>`
- Çalıştır: sim + collect + api + pnpm dev → /devices/<id>
- Karar: D-045
- Açık/sorun: ABB profilinde normalize active_power_limit_pct yok → "Gerçekleşen" şimdilik "—" (Faz 4)
