# Faz 9 — eski devir notları

### 01a-org-yonetimi-izolasyon — tamam (a44a22a)
- Ne var: db/orgs.py (`usage`, `check_limits`, `OrgLimitError`, `create_org`, `set_limits`, `set_active`), migration 0015 (orgs.active/max_*), `sunowl org add|list|limits|suspend|resume`; api/org.py GET /org; POST /users, PUT /users/{id}/active; auth `valid_user` (askıdaki org/pasif kullanıcı: istek, yenileme, WS red)
- Sonraki adımın kullanacağı: `valid_user(session, claims)`, `auth.login` akışı (2FA ikinci adımı buraya)
- Çalıştır: uv run pytest -q tests/test_tenancy.py
- Karar: D-080 (org yönetimi CLI'da; OpenAPI tabanlı izolasyon testi)
- Açık/sorun: web'de org/kullanıcı yönetim ekranı yok (API hazır)

### 01b-totp-2fa — tamam (ac24d72)
- Ne var: api/totp.py (`verify`, `otpauth_uri`, yedek kodlar), api/mfa.py (/auth/2fa/setup|enable|backup-codes|disable), auth `login` → 202 `MfaChallenge`, POST /auth/login/2fa, `needs_2fa_setup`; PUT /org/security, POST /users/{id}/2fa/reset; migration 0016; web giriş kod adımı + settings/SettingsPage.tsx (QR, yedek kodlar, org sınırları ve 2FA zorunluluğu)
- Sonraki adımın kullanacağı: /org (sınır/kullanım), `sunowl org` CLI; ayarlar sayfası yeni bölümler için iskelet
- Çalıştır: uv run pytest -q tests/test_2fa.py tests/test_tenancy.py
- Karar: D-081 (TOTP, kilit, org zorunluluğu)
- Açık/sorun: web'de kullanıcı yönetimi listesi yok (API var); kurtarma e-postası yok (admin sıfırlar)
