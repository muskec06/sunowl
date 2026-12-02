# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-6/03b-scheduler
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-5-faz-sonu](reports/2026-12-02-faz-5-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | tamam |
| 6 | Kısıtlama otomasyonu | 6 | aktif |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 6 — Kısıtlama otomasyonu

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-fiyat-altyapisi](steps/faz-6/01a-fiyat-altyapisi.md) | tamam | 2be5141 |
| [01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |
| [02-zaman-plani](steps/faz-6/02-zaman-plani.md) | tamam | a9387d7 |
| [03a-fiyat-kurallari](steps/faz-6/03a-fiyat-kurallari.md) | tamam | da4fc9a |
| [03b-scheduler](steps/faz-6/03b-scheduler.md) | bekliyor | |
| [04-plan-ekrani](steps/faz-6/04-plan-ekrani.md) | bekliyor | |
| [05-kuru-calistirma](steps/faz-6/05-kuru-calistirma.md) | bekliyor | |
| [06-faz6-kapisi](steps/faz-6/06-faz6-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 03a-fiyat-kurallari — tamam (da4fc9a)
- Ne var: sunowl/curtail/price_rules.py (PriceRule, Tier, TierLevel, tier_series, price_windows); schedule.build_plan(..., extra=windows), Leveled protokolü
- Sonraki adımın kullanacağı: build_plan(fleet, schedule_rules, start, end, holidays, extra=price_windows(price_rules, [(ts, price)])) ; load_prices (prices/store.py)
- Çalıştır: uv run pytest -q tests/test_price_rules.py tests/test_schedule.py
- Karar: D-061
- Açık/sorun: 03 iki parçaya bölündü (03a saf mantık, 03b saklama + scheduler süreci)

### 02-zaman-plani — tamam (a9387d7)
- Ne var: sunowl/curtail/schedule.py (ScheduleRule.active_day/window/matches/setpoint, build_plan, Segment, setpoint_at)
- Sonraki adımın kullanacağı: build_plan(fleet, rules, start, end, holidays) → {(site, device_name): [Segment(start, end, pct, rule)]}; PTF kuralları aynı Segment biçimini üretmeli
- Çalıştır: uv run pytest -q tests/test_schedule.py
- Karar: D-060
- Açık/sorun: kurallar henüz saklanmıyor (DB tablo + API 03/04'te); tatil listesi kaynağı yok (config/elle)

### 01a-fiyat-altyapisi — tamam (2be5141)
- Ne var: sunowl/prices/provider.py (PriceProvider, HourPrice, day_hours, SimPriceProvider, StaticProvider, PriceUnavailable), store.py (upsert_prices, load_prices, PriceFetcher.tick), api/prices.py (GET /prices, PUT /prices/manual), PriceRow + göç 0008, CLI `sunowl prices fetch`
- Sonraki adımın kullanacağı: load_prices(s, org_id, start, end) → saatlik PriceRow; day_hours(day)
- Çalıştır: uv run sunowl prices fetch --day 2026-06-21 ; uv run pytest -q tests/test_prices.py
- Karar: D-059
- Açık/sorun: 01b-epias-ptf ertelendi (EPİAŞ hesabı + gerçek örnek yanıtlar); Telegram/SMTP kurulumu da kullanıcı isteğiyle ertelendi
