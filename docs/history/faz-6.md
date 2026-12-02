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
