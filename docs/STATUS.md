# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-6/05-kuru-calistirma
**Rapor sayacı:** 1/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-6-ara](reports/2026-12-02-faz-6-ara.md)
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
| [03b-scheduler](steps/faz-6/03b-scheduler.md) | tamam | b290706 |
| [04-plan-ekrani](steps/faz-6/04-plan-ekrani.md) | tamam | 6f0a5a1 |
| [05-kuru-calistirma](steps/faz-6/05-kuru-calistirma.md) | bekliyor | |
| [06-faz6-kapisi](steps/faz-6/06-faz6-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 04-plan-ekrani — tamam (6f0a5a1)
- Ne var: GET /curtail/plan (api/curtail.py), curtail/fleet_db.py (fleet_from_db), schedule.site_bands/Band; web apps/web/src/plan/ (PlanPage, RuleEditor, toBody, api.ts: usePlan/useRules/useRuleAction/parseTiers/setpointSteps), /plan rotası + menü
- Sonraki adımın kullanacağı: fleet_from_db(s, org_id); build_plan + price_windows + site_bands; /curtail/plan yanıt biçimi
- Çalıştır: pnpm -C apps/web exec vitest run src/plan ; uv run pytest -q tests/test_scheduler.py
- Karar: D-063
- Açık/sorun: tatil listesi için arayüz yok (orgs.settings.holidays elle)

### 03b-scheduler — tamam (b290706)
- Ne var: sunowl/curtail/scheduler.py (Scheduler.tick/plan_now/run, parse_rules), api/curtail.py (/curtail/rules CRUD, PUT /sites/{id}/auto-curtail), CurtailRuleRow + SiteRow.auto_curtail (göç 0009), keepalive._lapse, CLI `sunowl schedule`
- Sonraki adımın kullanacağı: Scheduler.plan_now(s, t) → {device_id: pct|None}; parse_rules; GET /curtail/rules; /prices
- Çalıştır: uv run pytest -q tests/test_scheduler.py ; uv run sunowl schedule --config data/fleet.yaml
- Karar: D-062
- Açık/sorun: plan önizleme uç noktası (24/48 saat) yok — 04'te; tatil düzenleme API'si yok

### 03a-fiyat-kurallari — tamam (da4fc9a)
- Ne var: sunowl/curtail/price_rules.py (PriceRule, Tier, TierLevel, tier_series, price_windows); schedule.build_plan(..., extra=windows), Leveled protokolü
- Sonraki adımın kullanacağı: build_plan(fleet, schedule_rules, start, end, holidays, extra=price_windows(price_rules, [(ts, price)])) ; load_prices (prices/store.py)
- Çalıştır: uv run pytest -q tests/test_price_rules.py tests/test_schedule.py
- Karar: D-061
- Açık/sorun: 03 iki parçaya bölündü (03a saf mantık, 03b saklama + scheduler süreci)
