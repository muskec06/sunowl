# Eski devir notları

### faz-4/06-faz4-kapisi — tamam (c6d9ae9)
- Ne var: scripts/gate_faz4.py (sim+collect+api, yetkisiz komut reddi, 350 inverter %30, keepalive, collector SIGKILL, audit zinciri), evals/faz4_gate.json; runner.dispatch_pending (cihaz kesişimine göre paralel/sıralı), DeviceResult.readback_s
- Sonuç: 350/350 doğrulandı 43,8 sn; broadcast gönderim+geri okuma ≤ 4,4 sn; keepalive 150 sn %30 tuttu; collector öldürülünce ilk yükselme 110 sn, tümü %100 153 sn; 10/10 audit zinciri tam
- Çalıştır: uv run python scripts/gate_faz4.py --json evals/faz4_gate.json (~6 dk)
- Karar: D-054

### faz-5/01-alarm-motoru — tamam (8924ba6)
- Ne var: sunowl/alarms/engine.py (AlarmEngine.observe/comm_event/evaluate/restore, AlarmKey, Change), store.py (AlarmStore.apply/load_active), service.py (AlarmService, collect'e bağlı); profil `alarms:` (Profile.alarms.severity), core AlarmPolicy (Fleet.alarms), Site.lat/lon, core/sun.py
- Sonraki adımın kullanacağı: events kind='alarm' (code, severity, cleared_at, ack_at/ack_by, data.source/repeats); onay için ack_at/ack_by yazılır
- Çalıştır: uv run pytest -q tests/test_alarms.py
- Karar: D-055
- Açık/sorun: HealthStore 'comm' olayları ayrıca kalıyor (günlük); alarm değişimleri henüz NOTIFY ile canlı yayılmıyor

### 04-faz5-kapisi — tamam (03e7e73)
- Ne var: scripts/gate_faz5.py (sim 10×35 + collector + AlarmService + Notifier sahte kanal, 5 dalga × 10 arıza), evals/faz5_gate.json; engine kök neden bastırma (D-058)
- Sonuç: 50/50 alarm zamanında (p50 8,1 sn, maks 19,2 sn — haberleşme kaybı; kod 9,1, düşük perf. 10,1, gateway 5,1 sn); yanlış alarm 0/50 (%0); 100/100 bildirim gönderildi; ısınmada 0 alarm
- Sonraki adımın kullanacağı: Faz 6 — EventRow kind=alarm, NotificationRow outbox (yeni olay türleri için de kullanılabilir)
- Çalıştır: uv run python scripts/gate_faz5.py --json evals/faz5_gate.json (~10 dk)
- Karar: D-058
- Açık/sorun: izolasyon ve sıcaklık arızaları simülatörde yok (yalnız birim testte); gerçek Telegram/SMTP hesabı yok

### 03-bildirim — tamam (e1a17da)
- Ne var: sunowl/alarms/channels.py (TelegramChannel, EmailChannel, FakeChannel, NotifySecrets, build_channels), sunowl/alarms/notify.py (Notifier.tick/process/queue_summary, skip_reason, format_item), NotificationRow + göç 0007, models NotifyPolicy/NotifyRule, .env.example
- Sonraki adımın kullanacağı: `sunowl notify --config data/fleet.yaml [--test|--send-test]`; Notifier(org_id, policy, channels, sessions, now)
- Çalıştır: uv run pytest -q tests/test_notify.py
- Karar: D-057
- Açık/sorun: gerçek Telegram bot token ve SMTP hesabı yok (kullanıcı kararı); şimdilik yalnız sahte kanal/mock ile test edildi. Bir kuralda alıcılardan biri hata verirse yeniden denemede önceki alıcılara da tekrar gider.

### 02-alarm-merkezi — tamam (174f61d)
- Ne var: sunowl/api/alarms.py (list_alarms, alarm_summary, ack_alarm, add_note), apps/web/src/alarms/ (AlarmsPage, SeverityBadge, useAlarms, useAlarmSummary, useAlarmAction), SiteCard `alarms` prop
- Sonraki adımın kullanacağı: events kind=alarm satırları; AlarmStore.apply dönüşü (opened/reopened/cleared); AlarmOut şeması
- Çalıştır: uv run pytest -q tests/test_api_alarms.py ; pnpm -C apps/web exec vitest run src/alarms
- Karar: D-056
- Açık/sorun: 03-bildirim dış hizmet (Telegram bot / SMTP hesabı) gerektiriyor — kullanıcıya soruldu

## Faz 5 — Alarm ve bildirim

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-alarm-motoru](steps/faz-5/01-alarm-motoru.md) | tamam | 8924ba6 |
| [02-alarm-merkezi](steps/faz-5/02-alarm-merkezi.md) | tamam | 174f61d |
| [03-bildirim](steps/faz-5/03-bildirim.md) | tamam | e1a17da |
| [04-faz5-kapisi](steps/faz-5/04-faz5-kapisi.md) | tamam | 03e7e73 |
