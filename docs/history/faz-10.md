# Eski devir notları

### 05-edge-secenegi — tamam (978e394)
- Ne var: docs/edge.md (A/B/C değerlendirmesi, kurulum); writer `spool_every_s` (kesintide periyodik diske yazma, `command_timeout`), collect SIGTERM → düzgün kapanış + spool; core/logs.py `unavailable`, `log_loop_error` (runner/keepalive/alarm tek satır uyarı)
- Sonraki adımın kullanacağı: tests/test_edge.py (slow: gerçek sim + collect, SIGTERM, yeniden oynatma) faz kapısında
- Çalıştır: uv run pytest -q tests/test_edge.py -m "slow or not slow"
- Karar: D-086 (mevcut collector + WireGuard; ingest API ertelendi)
- Açık/sorun: çok kiracılı barındırmada edge için ingest API + token gerekir; kesintide alarm geri yükleme yok

### 06-faz9-kapisi — tamam (f7c1159)
- Ne var: db/backup.py `restore_backup` (geçici DB'ye aç, manifestle doğrula, yeniden adlandırarak takas; eski DB `<ad>_before_<zaman>`), CLI `sunowl backup restore --yes`, scripts/restore.sh; install_test.py felaket kurtarma adımı; evals/install_test.json (pass)
- Sonraki adımın kullanacağı: kurulum paketi + yedek/geri yükleme pilot sunucusunda
- Çalıştır: uv run python scripts/install_test.py --ca /root/.ccr/ca-bundle.crt
- Karar: yok (rapor: docs/reports/2026-12-02-faz-9-faz-sonu.md)
- Açık/sorun: license_keys.txt boş (satıcı anahtarı); Faz 10 gerçek cihaz → kullanıcı onayı gerekli

### ek/01-marka-arayuz — tamam (8ba493f)
- Ne var: apps/web/src/brand (`SunOwlMark`, `Logo`, `icons`, `LangSwitch`), public/ (favicon.svg, PWA ikonları, manifest.webmanifest); AppShell (gruplu menü, kullanıcı kartı, tema/çıkış ikonları), LoginPage (marka paneli + dil seçici), KpiCard `icon`, `.card` stili; i18n `LANG_NAMES` + anahtar eşitliği testi; docs/kontrol-ve-bildirim.md
- Sonraki adımın kullanacağı: `icons`, `.card`, `KpiCard icon`; yeni dil = i18n/<dil>.json + LANGS
- Çalıştır: uv run python scripts/gate_faz3.py (ekran görüntüleri docs/screens/)
- Karar: D-087 (logo, token'lar, sistem yazı tipi)
- Açık/sorun: Lighthouse mobil 87 (önce 93); Telegram mesajları yalnız Türkçe; /sites hâlâ yer tutucu

### faz-6/01b-epias-ptf — tamam (78ecf4b)
- Ne var: sunowl/prices/epias.py (`EpiasProvider`, `EpiasSecrets`, `parse_mcp`, `local_midnight`); CLI `prices fetch --provider epias [--watch]`; compose `prices` servisi; .env.example `SUNOWL_EPIAS_*`; tests/test_epias.py (MockTransport, ağ yok)
- Sonraki adımın kullanacağı: `EpiasProvider(EpiasSecrets())` → `PriceFetcher` (kaynak "epias"; elle giriş ezilmez)
- Çalıştır: uv run sunowl prices fetch --provider epias --day 2026-12-04 (hesap .env'de olmalı)
- Karar: D-088
- Açık/sorun: Canlı doğrulanmadı (hesap yok); fixture doküman şemasıyla sentetik; endDate=startDate aynı günün 24 saatini verdiği varsayıldı (ilk canlı denemede kontrol)

### ek/02-yazma-kilidi — tamam (4da8ae7)
- Ne var: core/models.py (`Site.writes`=false varsayılan, `Gateway.writes` miras), collector/worker.py (`WritesLocked`, write() kuyruktan önce red), control/executor.py (yeniden deneme yok), control/service.py (`_unlocked` → 403), curtail/scheduler.py (`locked_skipped`), db/sync.py (audit `gateway.writes`), göç 0019; API `/sites` `locked_gateways`; web Kontrol uyarısı; tests/test_write_lock.py
- Sonraki adımın kullanacağı: `gateway.writes is True` = yazılabilir; gerçek saha config'i yazmadan `writes` vermemeli
- Çalıştır: uv run pytest -q tests/test_write_lock.py
- Karar: D-090
- Açık/sorun: test_sunspec_sim::test_poll_decodes_scaled_values yük altında ara sıra düşüyor (eskiden var, tek başına 5/5 geçiyor); kilitlenen hatta kalıcı sınır kalır (dinamik %100'e döner); yeni gateway eklenirken kilit açıksa ayrıca audit yok (yalnız değişiklik)

### ek/03-bakim-modu — tamam (fb11b48)
- Ne var: alarms/maintenance.py (`Window`, `windows`, `matching`, `create_window`, `end_window`, `queue_end_summaries`), alarms/store.py (bakımda bildirim yok, `silenced`), notify.py (bitiş özeti tick'te), analytics (`planned_out_slots`, göç 0020), api/maintenance.py (GET/POST /maintenance, POST /maintenance/{id}/end), AlarmOut.maintenance; web: Alarm merkezi Bakım sekmesi (MaintenancePanel), alarm satırı ve saha sayfası rozeti; tests/test_maintenance.py
- Sonraki adımın kullanacağı: devreye almada `POST /maintenance {site_id, hours, reason}`; analitikte availability planlı duruşu dışlar
- Çalıştır: uv run pytest -q tests/test_maintenance.py
- Karar: D-091
- Açık/sorun: Bakım özeti ve Telegram metinleri yalnız Türkçe; gateway kapsamı UI'da gateway listesinden (health uç noktası)

### ek/04a1-reaktif-izleme — tamam (4f89e65)
- Ne var: analytics/reactive.py (`reactive_energy`, `MonthReactive`, `month_reactive`, `changes_for`), site_daily `reactive_ind_varh/cap_varh` (göç 0021), rollup `reactive_alarms`, sim sayaç gece çekiş + kapasitif Q
- Sonraki adımın kullanacağı: `GET /sites/{id}/reactive?month=YYYY-MM` → {days, import_wh, ind|cap: {varh, pct, limit_pct, status}}
- Çalıştır: uv run pytest -q tests/test_reactive.py
- Karar: D-092 (yalnız ihracatsız dilimler; %80 uyarı, aşım kritik; < 50 kWh çekişte alarm yok)
- Açık/sorun: sınırlar (%20/%15) müşteri tarifesiyle teyit edilmeli; ABB inverter Q'su 04a2'de

### ek/04a2-reaktif-arayuz — tamam (cbadd93)
- Ne var: web site/ReactiveCard.tsx (oran + sınır çubuğu, durum rozeti), PowerChart sayaç Q serisi (2. eksen), format var/varh; API summary `reactive_var`/`cos_phi`, power `reactive`; reports `SiteReport.reactive_pct`, render `reactive_rows`
- Sonraki adımın kullanacağı: `GET /sites/{id}/power` → `reactive: [ts, var][]`; i18n `reactive.*`
- Çalıştır: uv run pytest -q tests/test_reactive.py ; pnpm -C apps/web vitest run src/site
- Karar: D-093 (ABB inverter Q eklenmedi, 🔬 faz-10'da doğrulanacak)
- Açık/sorun: rapor oranı dönem toplamı (ay ortası rapor = kısmi ay)

### faz-10/01a-salt-okuma-hazirlik — tamam (558dbec)
- Ne var: collector/probe.py (`read_only`, `check_values`, `check_counters`, `probe_site`, `ProbeReport.to_markdown`), cli `probe`, `collect --read-only`
- Sonraki adımın kullanacağı: docs/pilot/ges01-runbook.md, examples/fleet.pilot-ges01.example.yaml → data/fleet.yaml
- Çalıştır: uv run sunowl probe --site GES01 --out data/pilot/ges01-probe.md
- Karar: D-094 (iki katmanlı salt okuma; faz-10/01 → 01a/01b)
- Açık/sorun: 01b kullanıcı onayı + sunucu erişimi + gateway IP/inverter listesi ister; bu konteyner saha ağına erişemez

### ek/04b1-reaktif-kontrol-sim — tamam (f7ce31c)
- Ne var: profile `WriteStep/Readback.type` (u16/i16/f32), codec `encode_step/decode_step/resolve_step_number`, CommandType `set_reactive/set_power_factor/reset_reactive` (q_pct, pf), executor planları; ABB profili 301 Q + 506–514 ayar okuma + 3 yetenek; sim Q/PF fiziği, sayaç Q'suna inverter katkısı
- Sonraki adımın kullanacağı: `POST /commands {cmd_type: "set_power_factor", pf, target}` (mode=permanent, onay gerekli); i18n `control.cmd.*`
- Çalıştır: uv run pytest -q tests/test_reactive_control.py
- Karar: D-095 (yalnız permanent; negatif = kapasitif; onay gerekli)
- Açık/sorun: yavaş turda cihaz başına +1 istek (grid_q); okunan Q işareti sahada (04b3) doğrulanmalı

### ek/04b2-reaktif-kontrol-arayuz — tamam (5ecaaf4)
- Ne var: web control/api.ts (`CMD_TYPES` + reaktif tipler, `signed`, `paramText`), ControlPage reaktif alanları (Q % / cos φ + kapasitif/endüktif yön, açıklama), onay/izleme/geçmişte parametre metni; i18n `control.qPct/pf/exc/*`, `points.x_reactive_mode/x_permanent_*`
- Sonraki adımın kullanacağı: Kontrol ekranı → "Güç faktörü (cos φ) ayarla" (onaylı, permanent)
- Çalıştır: pnpm -C apps/web vitest run src/control
- Karar: yok (D-095'e göre: kapasitif = negatif)
- Açık/sorun: cihaz sayfası reaktif ayarı genel nokta listesinde gösteriyor (ayrı kart yok)

### ek/05-alarm-eskalasyonu — tamam (e062fa3)
- Ne var: NotifyRule `escalate_after_min`; alarms/notify.py `Notifier.queue_escalations`, `escalation_key/escalation_min`, `skip_reason` eskalasyon yönlendirmesi, `format_item` "⏫ Eskalasyon"
- Sonraki adımın kullanacağı: fleet.yaml `notify.rules: [{name: sef, channel: telegram, to: [...], min_severity: critical, escalate_after_min: 30}]`
- Çalıştır: uv run pytest -q tests/test_escalation.py
- Karar: D-096 (eskalasyon = gecikmeli bildirim kuralı; onay/kapanış/bakım düşürür; sessiz saat yok)
- Açık/sorun: kural düzenleme arayüzü yok (fleet.yaml); gerçek Telegram hesabı hâlâ ertelendi

### ek/06-epias-canli — tamam (1648553)
- Ne var: prices/epias.py `error_codes` (yalnız errorCode; gövde kullanıcı adını içeriyor), `NOT_PUBLISHED` (BUS)SEF1124 → "henüz yayımlanmamış"
- Canlı sonuç (2026-12-17): CAS TGT 201; PTF 16.12 24 saat 713,87…4300, 17.12 24 saat 2749,98…4500 TL/MWh; 18.12 14:00 öncesi SEF1124
- Sonraki adımın kullanacağı: ortamda SUNOWL_EPIAS_USERNAME/PASSWORD; `uv run sunowl prices fetch --provider epias [--watch]`
- Çalıştır: uv run pytest -q tests/test_epias.py
- Karar: yok
- Açık/sorun: hesap bilgileri bulut ortam değişkeninde düz metin (kullanıcı ekledi); üretim sunucusunda .env'e taşınmalı

### ek/07-kontrol-yalitimi — tamam (29f3347)
- Ne var: control/keepalive.py (`ControlGate.claim/refresh`, gateway başına `_refresh`), runner.py `_fail_interrupted`, `target_devices` devre dışı slave'leri de sayar
- Sonraki adımın kullanacağı: olay kodu `command_interrupted`; `Executor.execute(..., retries=)`
- Çalıştır: uv run pytest -q tests/test_control_isolation.py
- Karar: D-098
- Açık/sorun: giriş denemesi sınırı ve şifre değiştirme/sıfırlama yok; fleet.yaml'da olmayan cihaz broadcast'i duyar

### ek/08-arayuz-guven — tamam (cdb5d19)
- Ne var: api/commands.py `CommandScope` (`_outs`, sayfa başına tek sorgu); api/fleet.py `SiteSummary.worst_alarm/curtailed/curtail_min_pct/curtail_max_pct`; web components/LoadError.tsx (`LoadError`, `NoData`, `hasFailed`), CurtailBadge.tsx, live/LiveIndicator.tsx, live/store.ts `siteHealth/alarmTone`; ControlPage iki adımlı onay
- Sonraki adımın kullanacağı: yeni ekranda `<LoadError queries={[...]}/>` + boş panelde `<NoData query/>`; `siteHealth(summary)`
- Çalıştır: cd apps/web && pnpm exec vitest run ; bash scripts/check.sh (artık paralel)
- Karar: D-099
- Test: test_sunspec_sim'de saat donduruldu (yük altında kararsızdı)
- Açık/sorun: kısıtlama rozeti komut doğrulanınca görünür (rampa ≤ 90 s); "Etiket" hedefi o etiketi taşıyan TÜM sahalara gider (önizleme ve onay sahaları listeler)

### ek/09-arayuz-tamamlama — tamam (78fddbd)
- Ne var: web fleet/SitesPage.tsx (sıralanabilir liste) + fleet/useFleet.ts (genel bakışla ortak); pages/NotFound.tsx (menülü 404, `/sites/abc` dahil); AppShell telefon menüsü; audit/describe.ts (`actionText/targetText/detailText`); drivers/profile.py `enum_text`, `enum_label(..., lang)`; scripts/check.sh testleri 3 paralel grupta çalıştırır (4 dk → 2 dk)
- Ölçüm: 12 sayfa + 404, 390 ve 320 px genişlikte yatay taşma 0 (önce saha sayfası 543/390)
- Çalıştır: bash scripts/check.sh
- Karar: D-100
- Açık/sorun: ABB dışındaki markaların kod metinleri İngilizce; eskiden açılmış alarmların metni değişmez; 3. grup cila yapılmadı (tema değişince grafik rengi, sayı biçimi, sayfa başlıkları, odak/Esc)

### ek/10-etiket-sahasi — tamam (49cfca9)
- Ne var: control/commands.py `Target` (`{site_id, tag}`; site_id'siz etiket 422); aynı kural service.py (`_resolve_target`, `_unlocked`), runner.py `target_devices`, api/commands.py kapsamı, api/fleet.py inverter hedefi; web ControlPage + audit/describe.ts
- Çalıştır: uv run pytest -q tests/test_api_commands.py tests/test_commands.py
- Karar: D-101 (güncellemede API ve toplayıcı birlikte yenilenir)
- Açık/sorun: Etiketli komutun kısıtlama modu artık sahanın kendi ayarından gelir (eskiden hep dinamikti)

### ek/11-arayuz-cila — tamam (79460bf)
- Ne var: web components/theme.ts (`useThemeName`: grafikler tema değişince yeniden çizilir), components/title.ts (`usePageTitle`), components/ConfirmBox.tsx (odak kutuya, Esc kapatır, `returnTo` düğmesine döner), ControlPage `groupCurtailments` (eşit limitler tek satır, yenilenemeyenler ayrı), SitePage kart düzeni
- Yüzdeler `pctText` ile (tr %12,5 · en 12.5%); analiz sayfası başlığı ve boşlukları diğerleriyle aynı
- Doğrulama (simülatör): GES03 + `string1` komutu yalnız 7 inverteri kısıtladı; 390 px'te taşma 0
- Çalıştır: bash scripts/check.sh
- Açık/sorun: Takvim girişlerinin (ay/tarih) dili tarayıcıdan gelir; ısı haritası sayaç ve ışınım sensörünü de gösteriyor

### ek/12-giris-guvenligi — tamam (e11cea5)
- Ne var: api/settings.py `effective_secret`; api/throttle.py `Throttle`; api/auth.py `set_cookies`, `check_password`, `POST /auth/password`, `client_ip`; api/admin.py `reset_password`; `POST /users/{id}/password/reset`; CLI `user reset-password`, `user add --temporary`; göç 0022 (`session_epoch`, `must_change_password`, `revoked_sessions`); web Ayarlar → Şifre değiştir
- Düzelen hata: web oturumu 15 dakikada düşüyordu (yenileme çerezi `/auth` yolundaydı); Docker'da denetim kaydına Caddy'nin IP'si yazılıyordu (`FORWARDED_ALLOW_IPS`)
- Sonraki adımın kullanacağı: `UserOut.password_change_required`, `TempPasswordOut.temporary_password`
- Çalıştır: uv run pytest -q tests/test_login_security.py
- Karar: D-102
- Açık/sorun: deneme sayacı bellekte (API yeniden başlayınca sıfırlanır); açık WebSocket çıkışta sunucudan kapatılmaz; Caddy arkasında istemci IP'si gerçek kurulumda denenmedi

### ek/13-kullanici-ekrani — tamam (870761b)
- Ne var: web `/users` (users/UsersPage.tsx, yalnız yönetici): ekleme, rol, şifre/2FA sıfırlama, etkin/devre dışı; hepsi onay kutulu. API: `POST /users` şifresiz çağrılırsa `temporary_password` döner; `UserOut.active`
- Sonraki adımın kullanacağı: `ConfirmBox.returnTo` artık her HTML öğesini kabul eder
- Çalıştır: cd apps/web && pnpm exec vitest run src/users
- Karar: kimse kendi rolünü/etkinliğini değiştiremez; böylece her kuruluşta en az bir etkin yönetici kalır
- Açık/sorun: davet e-postası yok (gerçek SMTP hesabı bekliyor)

### ek/14-tatil-gunleri — tamam (3aefaa0)
- Ne var: db/holidays.py (`holiday_dates`, `store_holidays`), api/holidays.py (`GET/POST /holidays`, `DELETE /holidays/{day}`); web plan/HolidayPanel.tsx, kural formunda tatil seçimi
- Düzelen hata: web'de düzenlenen plan kuralının tatil, geçerlilik tarihi ve istisna günü ayarları siliniyordu
- Sonraki adımın kullanacağı: `orgs.settings` satır kilidiyle (`with_for_update`) değiştirilir; `config sync` de kilitler
- Çalıştır: uv run pytest -q tests/test_holidays.py
- Karar: `settings.holidays` ISO tarih listesi olarak kaldı (zamanlayıcı biçimi değişmedi), adlar `holiday_names`'te
- Açık/sorun: dini bayramlar elle girilir; yarım gün (arife) yok

### ek/15-bildirim-kurallari — tamam (d575229)
- Ne var: db/notify_policy.py (`stored_policy`, `store_policy`, `publish_file_policy`, `effective_policy`), api/notify.py (`GET/PUT /org/notify`, `POST /org/notify/test`), `Notifier.reload`; web `/notifications` (notify/NotifyPage.tsx, yalnız yönetici)
- Düzelen hata: hatalı e-posta adresi (satır sonu) notifier turunu düşürüyordu; artık yalnız o gönderim hata sayılır
- Çalıştır: uv run pytest -q tests/test_notify_rules.py
- Karar: D-103 (web'de kaydedilen kurallar `fleet.yaml`'daki `notify`'ın yerine geçer)
- Açık/sorun: gerçek Telegram/SMTP hesabıyla denenmedi; web'den `fleet.yaml`'a geri dönüş düğmesi yok; rapor e-posta listeleri hâlâ dosyada

### ek/16-pr-sutunu — tamam (fe3e085)
- Ne var: analytics/site.py `PeriodPR` (rapor da kullanır); `/analytics/energy` satır ve toplamda `pr`, `pr_days` (cihaz satırlarında boş); web Analiz tablosunda PR sütunu ve açıklaması
- Çalıştır: uv run pytest -q tests/test_site_pr.py
- Karar: D-104
- Açık/sorun: ışınım sensörü olmayan sahada PR yok; `dc_kwp` girilmemişse PR yüksek çıkar (ekranda yazıyor)

### ek/17-kurulum-testi-belgeler — tamam (dd1f1e7)
- Ne var: scripts/install_test.py (oturum yenileme, denetim IP'si, çöken servis kontrolleri), .github/workflows/install.yml, tests/test_dependencies.py; docs/vendors/ihtiyac-listesi.md; OZELLIKLER, MIMARI, kontrol-ve-bildirim, DEVAM güncel
- Düzelen hata: `httpx` yalnız dev grubundaydı → imajda bildirim servisi (2 Aralık'tan beri) ve ek/15'ten beri API çöküyordu; `reports` servisi SMTP yokken sürekli yeniden başlıyordu
- Çalıştır: uv run python scripts/install_test.py (Docker gerekir; TLS denetleyen ağda `--ca`)
- Karar: D-105
- Açık/sorun: ABB dışı profiller resmî belge bekliyor

### ek/18-entes-isinim — tamam (5ca7f19)
- Ne var: profiles/entes_mpr.yaml (düzeltildi), entes_mpr60.yaml (yeni), irradiance_sensor.yaml (IMT); codec `u64`, `Point.sf_step`
- Düzelen hata: Entes'te akım, güç, frekans, cosφ ve enerji adresleri yanlıştı; sensör sıcaklıkları 25 °C yüksek okunurdu
- Çalıştır: uv run pytest -q tests/test_meter_sensor.py
- Karar: D-106 (MPR-63 kullanan config `profile: entes_mpr60` yazmalı)
- Test: test_huawei saati 60x yerine gerçek hızda (yük altında rastgele düşüyordu)
- Açık/sorun: gerçek cihazda denenmedi; MPR-4x güç işareti tabloda yazmıyor, varsayım

### ek/19-huawei-sungrow — tamam (9f1a70e)
- Ne var: huawei_sun2000.yaml, sungrow_sg_cx.yaml belgeyle aynı; profilde kod aralığı, `alarms.valid_states` (codec), `alarms.bits` (alarm motoru)
- Düzelen hata: Sungrow MPPT9 adresi yanlıştı, olmayan girişler 6553 V / 655 A okunurdu, eski arıza kodu alarm kalırdı; Huawei uyarı bitleri alarm üretmiyordu, iki okuma bloğu tanımsız adres içeriyordu
- Çalıştır: uv run pytest -q tests/test_vendor_docs.py
- Karar: D-107
- Açık/sorun: gerçek cihazda denenmedi; Huawei 42019 geri dönüş süresi pilotta denenecek (D-007 için önemli)
