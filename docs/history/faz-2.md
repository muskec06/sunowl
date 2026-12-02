# Eski devir notları

### faz-1/06-faz1-kapisi — tamam (8a5e60f)
- Ne var: sunowl/bench.py (run_bench, average, compare), `sunowl bench [--start night --save-baseline]`, evals/faz1_gate.json, evals/bench_baseline.json
- Sonuç: 10×35, speed 60, 24 sa sim gün: hızlı tur p50 4,47 / maks 4,53 sn (≤15), 61 260 satır, kayıp 0, günlük enerji maks hata %0,014 (≤%0,5)
- Temel: p95 4,49 sn, hata 0, 40,9 satır/sn (2×120 sn)
- Çalıştır: uv run sunowl bench (temelle kıyaslar)
- Karar: D-036

### faz-2/01-api-iskelet — tamam (b0685cc)
- Ne var: sunowl/api/app.py (create_app, request-id middleware, /health, /version), settings.py (Settings, SUNOWL_ env/.env), errors.py (tek tip {"error": {code, message, request_id}}), deps.get_session; `sunowl api`
- Sonraki adımın kullanacağı: `create_app(Settings(...))`, `Depends(get_session)`, testlerde `app.router.lifespan_context` + httpx.ASGITransport
- Çalıştır: uv run sunowl api (OpenAPI: /docs)
- Açık/sorun: jwt_secret varsayılanı yalnız geliştirme içindir, üretimde .env zorunlu (Faz 9)
