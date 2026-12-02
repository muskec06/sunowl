# Eski devir notları

### 01-enerji — tamam (55eb5aa)
- Ne var: sunowl/analytics/energy.py (counter_energy, power_energy, site_day_stats, DayStats, Interval), analytics/rollup.py (rollup_day, Rollup.tick/run, days_to_refresh), api/analytics.py (GET /analytics/energy?start&end&group=day|month|total&site_id), keepalive.track_intervals; tablolar curtail_intervals, energy_daily (migration 0010); CLI `sunowl rollup [--day --days | --watch]`
- Sonraki adımın kullanacağı: energy_daily (energy_wh, curtail_loss_wh, curtailed_slots, production_slots, available_slots); site_day_stats'taki akran referansı performans için
- Çalıştır: uv run pytest -q tests/test_energy.py
- Karar: D-066
- Açık/sorun: rollup servisi docker-compose'da yok (scheduler/notify gibi; Faz 9); profil yedeği kısıtlı günleri de içerir (kaybı az tahmin edebilir)
