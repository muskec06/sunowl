# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-6/01-epias-ptf
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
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
| [03-bildirim](steps/faz-5/03-bildirim.md) | tamam | e1a17da |
| [04-faz5-kapisi](steps/faz-5/04-faz5-kapisi.md) | tamam | 03e7e73 |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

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
