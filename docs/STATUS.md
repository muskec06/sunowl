# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-9/03b-gozlem
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-8-faz-sonu](reports/2026-12-02-faz-8-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73), Faz 6 (f1cab3d), Faz 7 (250a39e), Faz 8 (e829502)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | tamam |
| 6 | Kısıtlama otomasyonu | 6 | tamam (01b ertelendi) |
| 7 | Analitik ve rapor | 7 | tamam |
| 8 | Çok marka | 8 | tamam |
| 9 | Ürünleşme | 8 | aktif |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 9 — Ürünleşme

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-org-yonetimi-izolasyon](steps/faz-9/01a-org-yonetimi-izolasyon.md) | tamam | a44a22a |
| [01b-totp-2fa](steps/faz-9/01b-totp-2fa.md) | tamam | ac24d72 |
| [02-kurulum-paketi](steps/faz-9/02-kurulum-paketi.md) | tamam | 601b4f5 |
| [03a-yedekleme](steps/faz-9/03a-yedekleme.md) | tamam | 5032e77 |
| [03b-gozlem](steps/faz-9/03b-gozlem.md) | bekliyor | |
| [04-lisans](steps/faz-9/04-lisans.md) | bekliyor | |
| [05-edge-secenegi](steps/faz-9/05-edge-secenegi.md) | bekliyor | |
| [06-faz9-kapisi](steps/faz-9/06-faz9-kapisi.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 03a-yedekleme — tamam (5032e77)
- Ne var: db/backup.py (`run_backup` pg_export_snapshot + manifest, `verify_backup` geçici DB, `to_prune`, `latest_manifest`), `sunowl backup run|verify|watch`, compose `backup` servisi, core/logs.py (`setup_logging`, JSON), imajda pg client 16 (PGDG)
- Sonraki adımın kullanacağı: `latest_manifest(dir)` ve backups/last_verify.json (03b metrik/sağlık ekranı)
- Çalıştır: uv run pytest -q tests/test_backup.py
- Karar: D-083 (yedek, doğrulama, saklama, JSON log)
- Açık/sorun: PITR yok; sunucu dışı kopya müşteride; docker build için bu konteynerde deploy/certs/build-ca.crt gerekir (gitignore)

### 02-kurulum-paketi — tamam (601b4f5)
- Ne var: Dockerfile (base + webbuild + Caddy `web`), deploy/docker-compose.yml (db, migrate, api, collector, schedule, rollup, notify, reports, web, `--profile sim`), deploy/Caddyfile, deploy/.env.example, deploy/certs/ (ek CA), scripts/install.sh, scripts/upgrade.sh, scripts/install_test.py, `sunowl config demo`, docs/kurulum.md
- Sonraki adımın kullanacağı: upgrade.sh'deki pg_dump/pg_restore akışı (03 yedekleme), `docker compose --project-directory deploy run --rm migrate <komut>`
- Çalıştır: uv run python scripts/install_test.py --ca /root/.ccr/ca-bundle.crt --json evals/install_test.json (~2 dk, Docker gerekir; bu konteynerde önce `dockerd &`)
- Karar: D-082 (Compose + Caddy otomatik TLS, sihirbaz, yükseltme)
- Açık/sorun: imajlar sunucuda derleniyor (kayıt defteri/hazır imaj yok); temiz VM yerine konteyner içi Docker'da temiz kopya ile test edildi

### 01b-totp-2fa — tamam (ac24d72)
- Ne var: api/totp.py (`verify`, `otpauth_uri`, yedek kodlar), api/mfa.py (/auth/2fa/setup|enable|backup-codes|disable), auth `login` → 202 `MfaChallenge`, POST /auth/login/2fa, `needs_2fa_setup`; PUT /org/security, POST /users/{id}/2fa/reset; migration 0016; web giriş kod adımı + settings/SettingsPage.tsx (QR, yedek kodlar, org sınırları ve 2FA zorunluluğu)
- Sonraki adımın kullanacağı: /org (sınır/kullanım), `sunowl org` CLI; ayarlar sayfası yeni bölümler için iskelet
- Çalıştır: uv run pytest -q tests/test_2fa.py tests/test_tenancy.py
- Karar: D-081 (TOTP, kilit, org zorunluluğu)
- Açık/sorun: web'de kullanıcı yönetimi listesi yok (API var); kurtarma e-postası yok (admin sıfırlar)
