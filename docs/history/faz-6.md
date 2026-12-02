# Eski devir notları

### 01a-fiyat-altyapisi — tamam (2be5141)
- Ne var: sunowl/prices/provider.py (PriceProvider, HourPrice, day_hours, SimPriceProvider, StaticProvider, PriceUnavailable), store.py (upsert_prices, load_prices, PriceFetcher.tick), api/prices.py (GET /prices, PUT /prices/manual), PriceRow + göç 0008, CLI `sunowl prices fetch`
- Sonraki adımın kullanacağı: load_prices(s, org_id, start, end) → saatlik PriceRow; day_hours(day)
- Çalıştır: uv run sunowl prices fetch --day 2026-06-21 ; uv run pytest -q tests/test_prices.py
- Karar: D-059
- Açık/sorun: 01b-epias-ptf ertelendi (EPİAŞ hesabı + gerçek örnek yanıtlar); Telegram/SMTP kurulumu da kullanıcı isteğiyle ertelendi
