# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-10/01b-salt-okuma-ges01
**Rapor sayacı:** 1/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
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
| 6 | Kısıtlama otomasyonu | 6 | tamam (01b Faz 10 içinde) |
| 7 | Analitik ve rapor | 7 | tamam |
| 8 | Çok marka | 8 | tamam |
| 9 | Ürünleşme | 8 | tamam |
| 10 | Pilot (gerçek sahalar) | 6 (+8 ek) | aktif |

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
| [ek/06-epias-canli](steps/ek/06-epias-canli.md) | bekliyor | |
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

### ek/05-alarm-eskalasyonu — tamam (e062fa3)
- Ne var: NotifyRule `escalate_after_min`; alarms/notify.py `Notifier.queue_escalations`, `escalation_key/escalation_min`, `skip_reason` eskalasyon yönlendirmesi, `format_item` "⏫ Eskalasyon"
- Sonraki adımın kullanacağı: fleet.yaml `notify.rules: [{name: sef, channel: telegram, to: [...], min_severity: critical, escalate_after_min: 30}]`
- Çalıştır: uv run pytest -q tests/test_escalation.py
- Karar: D-096 (eskalasyon = gecikmeli bildirim kuralı; onay/kapanış/bakım düşürür; sessiz saat yok)
- Açık/sorun: kural düzenleme arayüzü yok (fleet.yaml); gerçek Telegram hesabı hâlâ ertelendi

### ek/04b2-reaktif-kontrol-arayuz — tamam (5ecaaf4)
- Ne var: web control/api.ts (`CMD_TYPES` + reaktif tipler, `signed`, `paramText`), ControlPage reaktif alanları (Q % / cos φ + kapasitif/endüktif yön, açıklama), onay/izleme/geçmişte parametre metni; i18n `control.qPct/pf/exc/*`, `points.x_reactive_mode/x_permanent_*`
- Sonraki adımın kullanacağı: Kontrol ekranı → "Güç faktörü (cos φ) ayarla" (onaylı, permanent)
- Çalıştır: pnpm -C apps/web vitest run src/control
- Karar: yok (D-095'e göre: kapasitif = negatif)
- Açık/sorun: cihaz sayfası reaktif ayarı genel nokta listesinde gösteriyor (ayrı kart yok)

### ek/04b1-reaktif-kontrol-sim — tamam (f7ce31c)
- Ne var: profile `WriteStep/Readback.type` (u16/i16/f32), codec `encode_step/decode_step/resolve_step_number`, CommandType `set_reactive/set_power_factor/reset_reactive` (q_pct, pf), executor planları; ABB profili 301 Q + 506–514 ayar okuma + 3 yetenek; sim Q/PF fiziği, sayaç Q'suna inverter katkısı
- Sonraki adımın kullanacağı: `POST /commands {cmd_type: "set_power_factor", pf, target}` (mode=permanent, onay gerekli); i18n `control.cmd.*`
- Çalıştır: uv run pytest -q tests/test_reactive_control.py
- Karar: D-095 (yalnız permanent; negatif = kapasitif; onay gerekli)
- Açık/sorun: yavaş turda cihaz başına +1 istek (grid_q); okunan Q işareti sahada (04b3) doğrulanmalı
