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

### 02-kurulum-paketi — tamam (601b4f5)
- Ne var: Dockerfile (base + webbuild + Caddy `web`), deploy/docker-compose.yml (db, migrate, api, collector, schedule, rollup, notify, reports, web, `--profile sim`), deploy/Caddyfile, deploy/.env.example, deploy/certs/ (ek CA), scripts/install.sh, scripts/upgrade.sh, scripts/install_test.py, `sunowl config demo`, docs/kurulum.md
- Sonraki adımın kullanacağı: upgrade.sh'deki pg_dump/pg_restore akışı (03 yedekleme), `docker compose --project-directory deploy run --rm migrate <komut>`
- Çalıştır: uv run python scripts/install_test.py --ca /root/.ccr/ca-bundle.crt --json evals/install_test.json (~2 dk, Docker gerekir; bu konteynerde önce `dockerd &`)
- Karar: D-082 (Compose + Caddy otomatik TLS, sihirbaz, yükseltme)
- Açık/sorun: imajlar sunucuda derleniyor (kayıt defteri/hazır imaj yok); temiz VM yerine konteyner içi Docker'da temiz kopya ile test edildi

### 03a-yedekleme — tamam (5032e77)
- Ne var: db/backup.py (`run_backup` pg_export_snapshot + manifest, `verify_backup` geçici DB, `to_prune`, `latest_manifest`), `sunowl backup run|verify|watch`, compose `backup` servisi, core/logs.py (`setup_logging`, JSON), imajda pg client 16 (PGDG)
- Sonraki adımın kullanacağı: `latest_manifest(dir)` ve backups/last_verify.json (03b metrik/sağlık ekranı)
- Çalıştır: uv run pytest -q tests/test_backup.py
- Karar: D-083 (yedek, doğrulama, saklama, JSON log)
- Açık/sorun: PITR yok; sunucu dışı kopya müşteride; docker build için bu konteynerde deploy/certs/build-ca.crt gerekir (gitignore)

### 03b-gozlem — tamam (e7532c1)
- Ne var: db/heartbeat.py (`Heartbeat` daemon iş parçacığı, `beat`), migration 0017 service_heartbeats, tüm süreçlerde nabız (cli `_heartbeat`, api lifespan); api/system.py (`/metrics` token'lı Prometheus, `/system/health`), web system/SystemPage.tsx (admin "Sistem")
- Sonraki adımın kullanacağı: `ServiceHeartbeatRow` (lisans/edge durumu için `info`), `render_metrics`
- Çalıştır: uv run pytest -q tests/test_system.py
- Karar: D-084 (nabız, metrikler, sağlık ekranı)
- Açık/sorun: alarm kuralı/Alertmanager yok (harici izleme kapsam dışı); metrikler tek API örneğinden

## Faz 9 tablosu (kapandı, f7c1159)

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-org-yonetimi-izolasyon](../steps/faz-9/01a-org-yonetimi-izolasyon.md) | tamam | a44a22a |
| [01b-totp-2fa](../steps/faz-9/01b-totp-2fa.md) | tamam | ac24d72 |
| [02-kurulum-paketi](../steps/faz-9/02-kurulum-paketi.md) | tamam | 601b4f5 |
| [03a-yedekleme](../steps/faz-9/03a-yedekleme.md) | tamam | 5032e77 |
| [03b-gozlem](../steps/faz-9/03b-gozlem.md) | tamam | e7532c1 |
| [04-lisans](../steps/faz-9/04-lisans.md) | tamam | f93921f |
| [05-edge-secenegi](../steps/faz-9/05-edge-secenegi.md) | tamam | 978e394 |
| [06-faz9-kapisi](../steps/faz-9/06-faz9-kapisi.md) | tamam | f7c1159 |
| [faz-6/01b-epias-ptf](../steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

### 04-lisans — tamam (f93921f)
- Ne var: core/license.py (Ed25519 `sign`/`parse`/`evaluate`, `trusted_keys` ← license_keys.txt), db/license.py (`license_status`, `check_writable`, `is_release`, `install_license`), migration 0018 `license`; koruma: control/service (oluştur/onayla), runner `_claim`, scheduler (salt okumada yalnız kendi sınırlarını kaldırır), sync (güç artışı), api `writable` (kural/fiyat/oto-kısıtlama); api/licensing.py `/license/status`; web license/license.tsx (bant + ayarlar paneli); CLI `sunowl license keygen|issue|install|status`
- Sonraki adımın kullanacağı: `license_status(session).writes_allowed`; edge için lisans aynı kurulumda geçerli
- Çalıştır: uv run pytest -q tests/test_license.py
- Karar: D-085 (MWp+süre, 14 gün ek süre → salt okuma, sınır kaldırma her zaman serbest)
- Açık/sorun: license_keys.txt boş → denetim kapalı; satış öncesi satıcı `license keygen` çalıştırıp genel anahtarı commit etmeli (özel anahtar repo dışı). Lisans tüm org'ları kapsar (kurulum başına); /license/status kapasite kullanımını org yöneticisine gösterir
