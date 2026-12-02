# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-9/06-faz9-kapisi
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-9-ara](reports/2026-12-02-faz-9-ara.md)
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
| [03b-gozlem](steps/faz-9/03b-gozlem.md) | tamam | e7532c1 |
| [04-lisans](steps/faz-9/04-lisans.md) | tamam | f93921f |
| [05-edge-secenegi](steps/faz-9/05-edge-secenegi.md) | tamam | 978e394 |
| [06-faz9-kapisi](steps/faz-9/06-faz9-kapisi.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 05-edge-secenegi — tamam (978e394)
- Ne var: docs/edge.md (A/B/C değerlendirmesi, kurulum); writer `spool_every_s` (kesintide periyodik diske yazma, `command_timeout`), collect SIGTERM → düzgün kapanış + spool; core/logs.py `unavailable`, `log_loop_error` (runner/keepalive/alarm tek satır uyarı)
- Sonraki adımın kullanacağı: tests/test_edge.py (slow: gerçek sim + collect, SIGTERM, yeniden oynatma) faz kapısında
- Çalıştır: uv run pytest -q tests/test_edge.py -m "slow or not slow"
- Karar: D-086 (mevcut collector + WireGuard; ingest API ertelendi)
- Açık/sorun: çok kiracılı barındırmada edge için ingest API + token gerekir; kesintide alarm geri yükleme yok

### 04-lisans — tamam (f93921f)
- Ne var: core/license.py (Ed25519 `sign`/`parse`/`evaluate`, `trusted_keys` ← license_keys.txt), db/license.py (`license_status`, `check_writable`, `is_release`, `install_license`), migration 0018 `license`; koruma: control/service (oluştur/onayla), runner `_claim`, scheduler (salt okumada yalnız kendi sınırlarını kaldırır), sync (güç artışı), api `writable` (kural/fiyat/oto-kısıtlama); api/licensing.py `/license/status`; web license/license.tsx (bant + ayarlar paneli); CLI `sunowl license keygen|issue|install|status`
- Sonraki adımın kullanacağı: `license_status(session).writes_allowed`; edge için lisans aynı kurulumda geçerli
- Çalıştır: uv run pytest -q tests/test_license.py
- Karar: D-085 (MWp+süre, 14 gün ek süre → salt okuma, sınır kaldırma her zaman serbest)
- Açık/sorun: license_keys.txt boş → denetim kapalı; satış öncesi satıcı `license keygen` çalıştırıp genel anahtarı commit etmeli (özel anahtar repo dışı). Lisans tüm org'ları kapsar (kurulum başına); /license/status kapasite kullanımını org yöneticisine gösterir

### 03b-gozlem — tamam (e7532c1)
- Ne var: db/heartbeat.py (`Heartbeat` daemon iş parçacığı, `beat`), migration 0017 service_heartbeats, tüm süreçlerde nabız (cli `_heartbeat`, api lifespan); api/system.py (`/metrics` token'lı Prometheus, `/system/health`), web system/SystemPage.tsx (admin "Sistem")
- Sonraki adımın kullanacağı: `ServiceHeartbeatRow` (lisans/edge durumu için `info`), `render_metrics`
- Çalıştır: uv run pytest -q tests/test_system.py
- Karar: D-084 (nabız, metrikler, sağlık ekranı)
- Açık/sorun: alarm kuralı/Alertmanager yok (harici izleme kapsam dışı); metrikler tek API örneğinden
