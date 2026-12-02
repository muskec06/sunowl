# Eski devir notları

### 01a-fiyat-altyapisi — tamam (2be5141)
- Ne var: sunowl/prices/provider.py (PriceProvider, HourPrice, day_hours, SimPriceProvider, StaticProvider, PriceUnavailable), store.py (upsert_prices, load_prices, PriceFetcher.tick), api/prices.py (GET /prices, PUT /prices/manual), PriceRow + göç 0008, CLI `sunowl prices fetch`
- Sonraki adımın kullanacağı: load_prices(s, org_id, start, end) → saatlik PriceRow; day_hours(day)
- Çalıştır: uv run sunowl prices fetch --day 2026-06-21 ; uv run pytest -q tests/test_prices.py
- Karar: D-059
- Açık/sorun: 01b-epias-ptf ertelendi (EPİAŞ hesabı + gerçek örnek yanıtlar); Telegram/SMTP kurulumu da kullanıcı isteğiyle ertelendi

### 02-zaman-plani — tamam (a9387d7)
- Ne var: sunowl/curtail/schedule.py (ScheduleRule.active_day/window/matches/setpoint, build_plan, Segment, setpoint_at)
- Sonraki adımın kullanacağı: build_plan(fleet, rules, start, end, holidays) → {(site, device_name): [Segment(start, end, pct, rule)]}; PTF kuralları aynı Segment biçimini üretmeli
- Çalıştır: uv run pytest -q tests/test_schedule.py
- Karar: D-060
- Açık/sorun: kurallar henüz saklanmıyor (DB tablo + API 03/04'te); tatil listesi kaynağı yok (config/elle)

### 03a-fiyat-kurallari — tamam (da4fc9a)
- Ne var: sunowl/curtail/price_rules.py (PriceRule, Tier, TierLevel, tier_series, price_windows); schedule.build_plan(..., extra=windows), Leveled protokolü
- Sonraki adımın kullanacağı: build_plan(fleet, schedule_rules, start, end, holidays, extra=price_windows(price_rules, [(ts, price)])) ; load_prices (prices/store.py)
- Çalıştır: uv run pytest -q tests/test_price_rules.py tests/test_schedule.py
- Karar: D-061
- Açık/sorun: 03 iki parçaya bölündü (03a saf mantık, 03b saklama + scheduler süreci)

### 03b-scheduler — tamam (b290706)
- Ne var: sunowl/curtail/scheduler.py (Scheduler.tick/plan_now/run, parse_rules), api/curtail.py (/curtail/rules CRUD, PUT /sites/{id}/auto-curtail), CurtailRuleRow + SiteRow.auto_curtail (göç 0009), keepalive._lapse, CLI `sunowl schedule`
- Sonraki adımın kullanacağı: Scheduler.plan_now(s, t) → {device_id: pct|None}; parse_rules; GET /curtail/rules; /prices
- Çalıştır: uv run pytest -q tests/test_scheduler.py ; uv run sunowl schedule --config data/fleet.yaml
- Karar: D-062
- Açık/sorun: plan önizleme uç noktası (24/48 saat) yok — 04'te; tatil düzenleme API'si yok

### 04-plan-ekrani — tamam (6f0a5a1)
- Ne var: GET /curtail/plan (api/curtail.py), curtail/fleet_db.py (fleet_from_db), schedule.site_bands/Band; web apps/web/src/plan/ (PlanPage, RuleEditor, toBody, api.ts: usePlan/useRules/useRuleAction/parseTiers/setpointSteps), /plan rotası + menü
- Sonraki adımın kullanacağı: fleet_from_db(s, org_id); build_plan + price_windows + site_bands; /curtail/plan yanıt biçimi
- Çalıştır: pnpm -C apps/web exec vitest run src/plan ; uv run pytest -q tests/test_scheduler.py
- Karar: D-063
- Açık/sorun: tatil listesi için arayüz yok (orgs.settings.holidays elle)

### 06b-faz6-kapisi — tamam (f1cab3d)
- Ne var: scripts/gate_faz6.py (canlı sim, 3 saha × 35, GES01/02 otomatik, GES03 kontrol, 24 s @60×), evals/faz6_gate.json; control/runner.py enjekte saat düzeltmesi
- Sonuç: 75 600 örnek, yanlış 0 (35 tolerans içi), GES03 sapma 0; 9 komut hepsi verified; scheduler durunca 70 kısıtlı inverter 14 dk'da %100 (bütçe 25), 70 kiralama lapsed
- Sonraki adımın kullanacağı: Faz 7 — ölçüm tabloları, dryrun.measured_profile
- Çalıştır: uv run python scripts/gate_faz6.py --json evals/faz6_gate.json (~25 dk)
- Karar: D-065
- Açık/sorun: 01b-epias-ptf ertelendi (EPİAŞ hesabı); kapı sentetik fiyatla

### 06a-plan-dogrulama — tamam (3fd029d)
- Ne var: scripts/gate_faz6_plan.py (bağımsız referans: ref_schedule_active, ref_price_tiers, reference), evals/faz6_ptf_7d.json (7 gün sentetik sim PTF, EPİAŞ değil), evals/faz6_gate_plan.json
- Sonuç: 350 cihaz × 672 dilim = 235 200 karşılaştırma, fark 0; 54 040 dilim kısıtlı (%0: 19 950, %30: 19 180, %60: 10 430, %70: 4 480); 6 etkin kuralın hepsi en az bir dilimde kazanıyor; build_plan 0,09 sn
- Sonraki adımın kullanacağı: aynı kural seti (SCHEDULE, PRICE) canlı sim kapısında kullanılabilir
- Çalıştır: uv run python scripts/gate_faz6_plan.py --json evals/faz6_gate_plan.json
- Açık/sorun: gerçek EPİAŞ fiyatlarıyla tekrar (01b sonrası, --record yerine gerçek dosya)

### 05-kuru-calistirma — tamam (06b23b9)
- Ne var: sunowl/curtail/dryrun.py (evaluate, SiteImpact, DryRun, median_profile, measured_profile), GET /curtail/dryrun; web plan/DryRunPanel.tsx (useDryRun)
- Sonraki adımın kullanacağı: evaluate(fleet, plan, profile, prices, start, end); build_plan + price_windows (kapı: 7 günlük kayıtlı PTF ile elle hesap karşılaştırması)
- Çalıştır: uv run pytest -q tests/test_dryrun.py ; pnpm -C apps/web exec vitest run src/plan
- Karar: D-064
- Açık/sorun: beklenen profil saha ortalaması (cihaz farkları yok sayılır); ölçüm yoksa tahmin yok

## Faz 6 — Kısıtlama otomasyonu

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-fiyat-altyapisi](steps/faz-6/01a-fiyat-altyapisi.md) | tamam | 2be5141 |
| [01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |
| [02-zaman-plani](steps/faz-6/02-zaman-plani.md) | tamam | a9387d7 |
| [03a-fiyat-kurallari](steps/faz-6/03a-fiyat-kurallari.md) | tamam | da4fc9a |
| [03b-scheduler](steps/faz-6/03b-scheduler.md) | tamam | b290706 |
| [04-plan-ekrani](steps/faz-6/04-plan-ekrani.md) | tamam | 6f0a5a1 |
| [05-kuru-calistirma](steps/faz-6/05-kuru-calistirma.md) | tamam | 06b23b9 |
| [06a-plan-dogrulama](steps/faz-6/06a-plan-dogrulama.md) | tamam | 3fd029d |
| [06b-faz6-kapisi](steps/faz-6/06b-faz6-kapisi.md) | tamam | f1cab3d |
