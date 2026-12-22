# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-10/01b-salt-okuma-ges01 (kullanıcı onayı ve saha erişimi bekliyor)
**Rapor sayacı:** 1/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-22-faz-10-ara-3](reports/2026-12-22-faz-10-ara-3.md)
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
| 10 | Pilot (gerçek sahalar) | 6 (+14 ek) | aktif |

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
| [ek/10-etiket-sahasi](steps/ek/10-etiket-sahasi.md) (kullanıcı isteği) | bekliyor | |
| [ek/11-arayuz-cila](steps/ek/11-arayuz-cila.md) (kullanıcı isteği) | bekliyor | |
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

### ek/09-arayuz-tamamlama — tamam (78fddbd)
- Ne var: web fleet/SitesPage.tsx (sıralanabilir liste) + fleet/useFleet.ts (genel bakışla ortak); pages/NotFound.tsx (menülü 404, `/sites/abc` dahil); AppShell telefon menüsü; audit/describe.ts (`actionText/targetText/detailText`); drivers/profile.py `enum_text`, `enum_label(..., lang)`; scripts/check.sh testleri 3 paralel grupta çalıştırır (4 dk → 2 dk)
- Ölçüm: 12 sayfa + 404, 390 ve 320 px genişlikte yatay taşma 0 (önce saha sayfası 543/390)
- Çalıştır: bash scripts/check.sh
- Karar: D-100
- Açık/sorun: ABB dışındaki markaların kod metinleri İngilizce; eskiden açılmış alarmların metni değişmez; 3. grup cila yapılmadı (tema değişince grafik rengi, sayı biçimi, sayfa başlıkları, odak/Esc)

### ek/08-arayuz-guven — tamam (cdb5d19)
- Ne var: api/commands.py `CommandScope` (`_outs`, sayfa başına tek sorgu); api/fleet.py `SiteSummary.worst_alarm/curtailed/curtail_min_pct/curtail_max_pct`; web components/LoadError.tsx (`LoadError`, `NoData`, `hasFailed`), CurtailBadge.tsx, live/LiveIndicator.tsx, live/store.ts `siteHealth/alarmTone`; ControlPage iki adımlı onay
- Sonraki adımın kullanacağı: yeni ekranda `<LoadError queries={[...]}/>` + boş panelde `<NoData query/>`; `siteHealth(summary)`
- Çalıştır: cd apps/web && pnpm exec vitest run ; bash scripts/check.sh (artık paralel)
- Karar: D-099
- Test: test_sunspec_sim'de saat donduruldu (yük altında kararsızdı)
- Açık/sorun: kısıtlama rozeti komut doğrulanınca görünür (rampa ≤ 90 s); "Etiket" hedefi o etiketi taşıyan TÜM sahalara gider (önizleme ve onay sahaları listeler)

### ek/07-kontrol-yalitimi — tamam (29f3347)
- Ne var: control/keepalive.py (`ControlGate.claim/refresh`, gateway başına `_refresh`), runner.py `_fail_interrupted`, `target_devices` devre dışı slave'leri de sayar
- Sonraki adımın kullanacağı: olay kodu `command_interrupted`; `Executor.execute(..., retries=)`
- Çalıştır: uv run pytest -q tests/test_control_isolation.py
- Karar: D-098
- Açık/sorun: giriş denemesi sınırı ve şifre değiştirme/sıfırlama yok; fleet.yaml'da olmayan cihaz broadcast'i duyar
