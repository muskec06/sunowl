# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-10/01b-salt-okuma-ges01
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-22-faz-10-ara-4](reports/2026-12-22-faz-10-ara-4.md)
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
| 6 | Kısıtlama otomasyonu | 6 | tamam (01b Faz 10 içinde) |
| 7 | Analitik ve rapor | 7 | tamam |
| 8 | Çok marka | 8 | tamam |
| 9 | Ürünleşme | 8 | tamam |
| 10 | Pilot (gerçek sahalar) | 6 (+18 ek) | aktif |

## Faz 10 — Pilot (gerçek sahalar)

**Gerçek cihaz: her okuma/yazma adımı kullanıcının o oturumdaki açık onayıyla başlar (CLAUDE.md "Saha güvenliği").**

| Adım | Durum | Commit |
| --- | --- | --- |
| [ek/02-yazma-kilidi](steps/ek/02-yazma-kilidi.md) | tamam | 4da8ae7 |
| [ek/03-bakim-modu](steps/ek/03-bakim-modu.md) | tamam | fb11b48 |
| [ek/04a1-reaktif-izleme](steps/ek/04a1-reaktif-izleme.md) | tamam | 4f89e65 |
| [ek/04a2-reaktif-arayuz](steps/ek/04a2-reaktif-arayuz.md) | tamam | cbadd93 |
| [01a-salt-okuma-hazirlik](steps/faz-10/01a-salt-okuma-hazirlik.md) | tamam | 558dbec |
| [ek/04b1-reaktif-kontrol-sim](steps/ek/04b1-reaktif-kontrol-sim.md) | tamam | f7ce31c |
| [ek/04b2-reaktif-kontrol-arayuz](steps/ek/04b2-reaktif-kontrol-arayuz.md) | tamam | 5ecaaf4 |
| [ek/05-alarm-eskalasyonu](steps/ek/05-alarm-eskalasyonu.md) | tamam | e062fa3 |
| [ek/06-epias-canli](steps/ek/06-epias-canli.md) | tamam | 1648553 |
| [ek/07-kontrol-yalitimi](steps/ek/07-kontrol-yalitimi.md) | tamam | 29f3347 |
| [ek/08-arayuz-guven](steps/ek/08-arayuz-guven.md) (kullanıcı isteği) | tamam | cdb5d19 |
| [ek/09-arayuz-tamamlama](steps/ek/09-arayuz-tamamlama.md) (kullanıcı isteği) | tamam | 78fddbd |
| [ek/10-etiket-sahasi](steps/ek/10-etiket-sahasi.md) (kullanıcı isteği) | tamam | 49cfca9 |
| [ek/11-arayuz-cila](steps/ek/11-arayuz-cila.md) (kullanıcı isteği) | tamam | 79460bf |
| [ek/12-giris-guvenligi](steps/ek/12-giris-guvenligi.md) (kullanıcı isteği) | tamam | e11cea5 |
| [ek/13-kullanici-ekrani](steps/ek/13-kullanici-ekrani.md) (kullanıcı isteği) | tamam | 870761b |
| [ek/14-tatil-gunleri](steps/ek/14-tatil-gunleri.md) (kullanıcı isteği) | bekliyor | |
| [ek/15-bildirim-kurallari](steps/ek/15-bildirim-kurallari.md) (kullanıcı isteği) | bekliyor | |
| [01b-salt-okuma-ges01](steps/faz-10/01b-salt-okuma-ges01.md) | bekliyor | |
| [02-tum-sahalar-okuma](steps/faz-10/02-tum-sahalar-okuma.md) | bekliyor | |
| [03-tek-inverter-kontrol](steps/faz-10/03-tek-inverter-kontrol.md) | bekliyor | |
| [ek/04b3-reaktif-kontrol-saha](steps/ek/04b3-reaktif-kontrol-saha.md) | bekliyor | |
| [04-saha-kontrol](steps/faz-10/04-saha-kontrol.md) | bekliyor | |
| [05-otomatik-plan](steps/faz-10/05-otomatik-plan.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | tamam | 78ecf4b |
| [ek/01-marka-arayuz](steps/ek/01-marka-arayuz.md) (kullanıcı isteği) | tamam | 8ba493f |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Inter web fontu (@fontsource): mobil Lighthouse 93→79 (sınır 80) → sistem yazı tipi yığını (D-087)
- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### ek/13-kullanici-ekrani — tamam (870761b)
- Ne var: web `/users` (users/UsersPage.tsx, yalnız yönetici): ekleme, rol, şifre/2FA sıfırlama, etkin/devre dışı; hepsi onay kutulu. API: `POST /users` şifresiz çağrılırsa `temporary_password` döner; `UserOut.active`
- Sonraki adımın kullanacağı: `ConfirmBox.returnTo` artık her HTML öğesini kabul eder
- Çalıştır: cd apps/web && pnpm exec vitest run src/users
- Karar: kimse kendi rolünü/etkinliğini değiştiremez; böylece her kuruluşta en az bir etkin yönetici kalır
- Açık/sorun: davet e-postası yok (gerçek SMTP hesabı bekliyor)

### ek/12-giris-guvenligi — tamam (e11cea5)
- Ne var: api/settings.py `effective_secret`; api/throttle.py `Throttle`; api/auth.py `set_cookies`, `check_password`, `POST /auth/password`, `client_ip`; api/admin.py `reset_password`; `POST /users/{id}/password/reset`; CLI `user reset-password`, `user add --temporary`; göç 0022 (`session_epoch`, `must_change_password`, `revoked_sessions`); web Ayarlar → Şifre değiştir
- Düzelen hata: web oturumu 15 dakikada düşüyordu (yenileme çerezi `/auth` yolundaydı); Docker'da denetim kaydına Caddy'nin IP'si yazılıyordu (`FORWARDED_ALLOW_IPS`)
- Sonraki adımın kullanacağı: `UserOut.password_change_required`, `TempPasswordOut.temporary_password`
- Çalıştır: uv run pytest -q tests/test_login_security.py
- Karar: D-102
- Açık/sorun: deneme sayacı bellekte (API yeniden başlayınca sıfırlanır); açık WebSocket çıkışta sunucudan kapatılmaz; Caddy arkasında istemci IP'si gerçek kurulumda denenmedi

### ek/11-arayuz-cila — tamam (79460bf)
- Ne var: web components/theme.ts (`useThemeName`: grafikler tema değişince yeniden çizilir), components/title.ts (`usePageTitle`), components/ConfirmBox.tsx (odak kutuya, Esc kapatır, `returnTo` düğmesine döner), ControlPage `groupCurtailments` (eşit limitler tek satır, yenilenemeyenler ayrı), SitePage kart düzeni
- Yüzdeler `pctText` ile (tr %12,5 · en 12.5%); analiz sayfası başlığı ve boşlukları diğerleriyle aynı
- Doğrulama (simülatör): GES03 + `string1` komutu yalnız 7 inverteri kısıtladı; 390 px'te taşma 0
- Çalıştır: bash scripts/check.sh
- Açık/sorun: Takvim girişlerinin (ay/tarih) dili tarayıcıdan gelir; ısı haritası sayaç ve ışınım sensörünü de gösteriyor
