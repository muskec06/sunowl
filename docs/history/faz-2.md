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

### faz-2/02-kimlik-rol — tamam (7a9cc19)
- Ne var: sunowl/api/security.py (Role, hash/verify_password, create/decode_token), auth.py (/auth/login|refresh|logout|me, current_user, require_role, CurrentUser), users.py (/users, /users/{id}, PUT /users/{id}/role), admin.add_user; `sunowl user add`
- Sonraki adımın kullanacağı: `user: CurrentUser = Depends(current_user)` ve her sorguda `org_id == user.org_id`; başka org → 404
- Çalıştır: uv run sunowl user add --email admin@ornek.com --org demo
- Karar: D-037
- Açık/sorun: yenileme token'ı iptal listesi yok (logout yalnız çerezi siler); SSO/2FA Faz 9
