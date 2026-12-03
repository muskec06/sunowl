# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-10/01-salt-okuma-ges01
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-9-faz-sonu](reports/2026-12-02-faz-9-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73), Faz 6 (f1cab3d), Faz 7 (250a39e), Faz 8 (e829502), Faz 9 (f7c1159)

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
| 9 | Ürünleşme | 8 | tamam |
| 10 | Pilot (gerçek sahalar) | 5 | aktif |

## Faz 10 — Pilot (gerçek sahalar)

**Gerçek cihaz: her okuma/yazma adımı kullanıcının o oturumdaki açık onayıyla başlar (CLAUDE.md "Saha güvenliği").**

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-salt-okuma-ges01](steps/faz-10/01-salt-okuma-ges01.md) | bekliyor | |
| [02-tum-sahalar-okuma](steps/faz-10/02-tum-sahalar-okuma.md) | bekliyor | |
| [03-tek-inverter-kontrol](steps/faz-10/03-tek-inverter-kontrol.md) | bekliyor | |
| [04-saha-kontrol](steps/faz-10/04-saha-kontrol.md) | bekliyor | |
| [05-otomatik-plan](steps/faz-10/05-otomatik-plan.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |
| [ek/01-marka-arayuz](steps/ek/01-marka-arayuz.md) (kullanıcı isteği) | tamam | 8ba493f |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Inter web fontu (@fontsource): mobil Lighthouse 93→79 (sınır 80) → sistem yazı tipi yığını (D-087)
- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)


### ek/01-marka-arayuz — tamam (8ba493f)
- Ne var: apps/web/src/brand (`SunOwlMark`, `Logo`, `icons`, `LangSwitch`), public/ (favicon.svg, PWA ikonları, manifest.webmanifest); AppShell (gruplu menü, kullanıcı kartı, tema/çıkış ikonları), LoginPage (marka paneli + dil seçici), KpiCard `icon`, `.card` stili; i18n `LANG_NAMES` + anahtar eşitliği testi; docs/kontrol-ve-bildirim.md
- Sonraki adımın kullanacağı: `icons`, `.card`, `KpiCard icon`; yeni dil = i18n/<dil>.json + LANGS
- Çalıştır: uv run python scripts/gate_faz3.py (ekran görüntüleri docs/screens/)
- Karar: D-087 (logo, token'lar, sistem yazı tipi)
- Açık/sorun: Lighthouse mobil 87 (önce 93); Telegram mesajları yalnız Türkçe; /sites hâlâ yer tutucu

### 06-faz9-kapisi — tamam (f7c1159)
- Ne var: db/backup.py `restore_backup` (geçici DB'ye aç, manifestle doğrula, yeniden adlandırarak takas; eski DB `<ad>_before_<zaman>`), CLI `sunowl backup restore --yes`, scripts/restore.sh; install_test.py felaket kurtarma adımı; evals/install_test.json (pass)
- Sonraki adımın kullanacağı: kurulum paketi + yedek/geri yükleme pilot sunucusunda
- Çalıştır: uv run python scripts/install_test.py --ca /root/.ccr/ca-bundle.crt
- Karar: yok (rapor: docs/reports/2026-12-02-faz-9-faz-sonu.md)
- Açık/sorun: license_keys.txt boş (satıcı anahtarı); Faz 10 gerçek cihaz → kullanıcı onayı gerekli

### 05-edge-secenegi — tamam (978e394)
- Ne var: docs/edge.md (A/B/C değerlendirmesi, kurulum); writer `spool_every_s` (kesintide periyodik diske yazma, `command_timeout`), collect SIGTERM → düzgün kapanış + spool; core/logs.py `unavailable`, `log_loop_error` (runner/keepalive/alarm tek satır uyarı)
- Sonraki adımın kullanacağı: tests/test_edge.py (slow: gerçek sim + collect, SIGTERM, yeniden oynatma) faz kapısında
- Çalıştır: uv run pytest -q tests/test_edge.py -m "slow or not slow"
- Karar: D-086 (mevcut collector + WireGuard; ingest API ertelendi)
- Açık/sorun: çok kiracılı barındırmada edge için ingest API + token gerekir; kesintide alarm geri yükleme yok
