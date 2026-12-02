# Eski devir notları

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

### faz-2/03-okuma-uclari — tamam (9edd983)
- Ne var: sunowl/api/fleet.py: GET /sites, /sites/{id}/summary (power_w, energy_today_wh, online/offline/unknown, active_alarms, gateways up/down), /sites/{id}/devices, /devices/{id} (last_values, static_info), /devices/{id}/series?point&from&to&bucket, /events?site_id&device_id&kind&active&limit&before_id
- Sonraki adımın kullanacağı: SiteSummary/DeviceOut modelleri (canlı akış özetleri için), device_status.last_values
- Çalıştır: uv run pytest -q tests/test_api_fleet.py
- Karar: D-038
- Açık/sorun: saha özeti device_status.last_values'tan (anlık); günlük enerji UTC değil cihazın energy_day sayacından

### faz-2/04-canli-akis — tamam (a1f169f)
- Ne var: sunowl/api/live.py (LiveHub, Client, delta, summarize, /ws); health_store NOTIFY 'live'
- Sonraki adımın kullanacağı: ws `{"subscribe":[site_id]}` → `snapshot` / `delta` mesajları; app.state.live
- Çalıştır: uv run pytest -q tests/test_live.py
- Karar: D-039 (delta + 1 sn birleştirme, tek LISTEN bağlantısı)
- Açık/sorun: hub her itişte yeni asyncpg bağlantısı açar (havuz Faz 9 optimizasyonu olabilir)

### faz-2/05-faz2-kapisi — tamam (6cc03c2)
- Ne var: scripts/gate_faz2.py (run_gate, MATRIX, check_matrix, LiveProbe), tests/test_faz2_gate.py (yetki matrisi hızlı, küçük filo slow), evals/faz2_gate.json
- Sonuç: 71/71 yetki kontrolü; 350/350 cihaz canlı akışta, NOTIFY→istemci p95 1,04 sn (11 istemci); uçtan uca p95 2,96 sn
- Sonraki adımın kullanacağı: /auth/login çerezi, /sites, /sites/{id}/summary, /devices/{id}/series, /ws snapshot+delta
- Çalıştır: uv run python scripts/gate_faz2.py --json evals/faz2_gate.json
- Karar: D-040


## Faz 2 — API

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-api-iskelet](../steps/faz-2/01-api-iskelet.md) | tamam | b0685cc |
| [02-kimlik-rol](../steps/faz-2/02-kimlik-rol.md) | tamam | 7a9cc19 |
| [03-okuma-uclari](../steps/faz-2/03-okuma-uclari.md) | tamam | 9edd983 |
| [04-canli-akis](../steps/faz-2/04-canli-akis.md) | tamam | a1f169f |
| [05-faz2-kapisi](../steps/faz-2/05-faz2-kapisi.md) | tamam | 6cc03c2 |
