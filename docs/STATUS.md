# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-2/04-canli-akis
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-1-faz-sonu](reports/2026-12-02-faz-1-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | aktif |
| 3 | Web arayüzü | 6 | bekliyor |
| 4 | Güvenli kontrol | 6 | bekliyor |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 2 — API

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-api-iskelet](steps/faz-2/01-api-iskelet.md) | tamam | b0685cc |
| [02-kimlik-rol](steps/faz-2/02-kimlik-rol.md) | tamam | 7a9cc19 |
| [03-okuma-uclari](steps/faz-2/03-okuma-uclari.md) | tamam | 9edd983 |
| [04-canli-akis](steps/faz-2/04-canli-akis.md) | bekliyor | |
| [05-faz2-kapisi](steps/faz-2/05-faz2-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### faz-2/03-okuma-uclari — tamam (9edd983)
- Ne var: sunowl/api/fleet.py: GET /sites, /sites/{id}/summary (power_w, energy_today_wh, online/offline/unknown, active_alarms, gateways up/down), /sites/{id}/devices, /devices/{id} (last_values, static_info), /devices/{id}/series?point&from&to&bucket, /events?site_id&device_id&kind&active&limit&before_id
- Sonraki adımın kullanacağı: SiteSummary/DeviceOut modelleri (canlı akış özetleri için), device_status.last_values
- Çalıştır: uv run pytest -q tests/test_api_fleet.py
- Karar: D-038
- Açık/sorun: saha özeti device_status.last_values'tan (anlık); günlük enerji UTC değil cihazın energy_day sayacından

### faz-2/02-kimlik-rol — tamam (7a9cc19)
- Ne var: sunowl/api/security.py (Role, hash/verify_password, create/decode_token), auth.py (/auth/login|refresh|logout|me, current_user, require_role, CurrentUser), users.py (/users, /users/{id}, PUT /users/{id}/role), admin.add_user; `sunowl user add`
- Sonraki adımın kullanacağı: `user: CurrentUser = Depends(current_user)` ve her sorguda `org_id == user.org_id`; başka org → 404
- Çalıştır: uv run sunowl user add --email admin@ornek.com --org demo
- Karar: D-037
- Açık/sorun: yenileme token'ı iptal listesi yok (logout yalnız çerezi siler); SSO/2FA Faz 9

### faz-2/01-api-iskelet — tamam (b0685cc)
- Ne var: sunowl/api/app.py (create_app, request-id middleware, /health, /version), settings.py (Settings, SUNOWL_ env/.env), errors.py (tek tip {"error": {code, message, request_id}}), deps.get_session; `sunowl api`
- Sonraki adımın kullanacağı: `create_app(Settings(...))`, `Depends(get_session)`, testlerde `app.router.lifespan_context` + httpx.ASGITransport
- Çalıştır: uv run sunowl api (OpenAPI: /docs)
- Açık/sorun: jwt_secret varsayılanı yalnız geliştirme içindir, üretimde .env zorunlu (Faz 9)
