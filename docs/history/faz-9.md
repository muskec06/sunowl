# Faz 9 — eski devir notları

### 01a-org-yonetimi-izolasyon — tamam (a44a22a)
- Ne var: db/orgs.py (`usage`, `check_limits`, `OrgLimitError`, `create_org`, `set_limits`, `set_active`), migration 0015 (orgs.active/max_*), `sunowl org add|list|limits|suspend|resume`; api/org.py GET /org; POST /users, PUT /users/{id}/active; auth `valid_user` (askıdaki org/pasif kullanıcı: istek, yenileme, WS red)
- Sonraki adımın kullanacağı: `valid_user(session, claims)`, `auth.login` akışı (2FA ikinci adımı buraya)
- Çalıştır: uv run pytest -q tests/test_tenancy.py
- Karar: D-080 (org yönetimi CLI'da; OpenAPI tabanlı izolasyon testi)
- Açık/sorun: web'de org/kullanıcı yönetim ekranı yok (API hazır)
