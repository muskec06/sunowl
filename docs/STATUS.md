# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-5/03-bildirim
**Rapor sayacı:** 2/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-4-faz-sonu](reports/2026-12-02-faz-4-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | aktif |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 5 — Alarm ve bildirim

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-alarm-motoru](steps/faz-5/01-alarm-motoru.md) | tamam | 8924ba6 |
| [02-alarm-merkezi](steps/faz-5/02-alarm-merkezi.md) | tamam | 174f61d |
| [03-bildirim](steps/faz-5/03-bildirim.md) | bekliyor | |
| [04-faz5-kapisi](steps/faz-5/04-faz5-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 02-alarm-merkezi — tamam (174f61d)
- Ne var: sunowl/api/alarms.py (list_alarms, alarm_summary, ack_alarm, add_note), apps/web/src/alarms/ (AlarmsPage, SeverityBadge, useAlarms, useAlarmSummary, useAlarmAction), SiteCard `alarms` prop
- Sonraki adımın kullanacağı: events kind=alarm satırları; AlarmStore.apply dönüşü (opened/reopened/cleared); AlarmOut şeması
- Çalıştır: uv run pytest -q tests/test_api_alarms.py ; pnpm -C apps/web exec vitest run src/alarms
- Karar: D-056
- Açık/sorun: 03-bildirim dış hizmet (Telegram bot / SMTP hesabı) gerektiriyor — kullanıcıya soruldu

### faz-5/01-alarm-motoru — tamam (8924ba6)
- Ne var: sunowl/alarms/engine.py (AlarmEngine.observe/comm_event/evaluate/restore, AlarmKey, Change), store.py (AlarmStore.apply/load_active), service.py (AlarmService, collect'e bağlı); profil `alarms:` (Profile.alarms.severity), core AlarmPolicy (Fleet.alarms), Site.lat/lon, core/sun.py
- Sonraki adımın kullanacağı: events kind='alarm' (code, severity, cleared_at, ack_at/ack_by, data.source/repeats); onay için ack_at/ack_by yazılır
- Çalıştır: uv run pytest -q tests/test_alarms.py
- Karar: D-055
- Açık/sorun: HealthStore 'comm' olayları ayrıca kalıyor (günlük); alarm değişimleri henüz NOTIFY ile canlı yayılmıyor

### faz-4/06-faz4-kapisi — tamam (c6d9ae9)
- Ne var: scripts/gate_faz4.py (sim+collect+api, yetkisiz komut reddi, 350 inverter %30, keepalive, collector SIGKILL, audit zinciri), evals/faz4_gate.json; runner.dispatch_pending (cihaz kesişimine göre paralel/sıralı), DeviceResult.readback_s
- Sonuç: 350/350 doğrulandı 43,8 sn; broadcast gönderim+geri okuma ≤ 4,4 sn; keepalive 150 sn %30 tuttu; collector öldürülünce ilk yükselme 110 sn, tümü %100 153 sn; 10/10 audit zinciri tam
- Çalıştır: uv run python scripts/gate_faz4.py --json evals/faz4_gate.json (~6 dk)
- Karar: D-054
