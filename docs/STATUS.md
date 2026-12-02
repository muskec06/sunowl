# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-4/04b-kontrol-ui
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-4-ara](reports/2026-12-02-faz-4-ara.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | aktif |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 4 — Güvenli kontrol

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-komut-modeli](steps/faz-4/01-komut-modeli.md) | tamam | 3a734fa |
| [02-yurutucu](steps/faz-4/02-yurutucu.md) | tamam | 2b865ce |
| [03-keepalive](steps/faz-4/03-keepalive.md) | tamam | 11fac25 |
| [04a-kontrol-api](steps/faz-4/04a-kontrol-api.md) | tamam | f379fd4 |
| [04b-kontrol-ui](steps/faz-4/04b-kontrol-ui.md) | bekliyor | |
| [05-audit](steps/faz-4/05-audit.md) | bekliyor | |
| [06-faz4-kapisi](steps/faz-4/06-faz4-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### faz-4/04a-kontrol-api — tamam (f379fd4)
- Ne var: sunowl/api/commands.py: POST /commands, /commands/preview, /commands/{id}/approve|reject|cancel, GET /commands?status&site_id&device_id&limit&before_id, GET /commands/{id}, GET /curtailments?site_id; runner.target_devices(session, org_id, target)
- Sonraki adımın kullanacağı: CommandOut (status, result.devices[id].ok/error/readback/power_w), PreviewOut (devices, nominal_kw, limit_kw, needs_approval, mode), CurtailmentOut
- Çalıştır: uv run pytest -q tests/test_api_commands.py
- Karar: D-051; adım 04 → 04a/04b bölündü; ara rapor 2026-12-02-faz-4-ara

### faz-4/03-keepalive — tamam (11fac25)
- Ne var: control/keepalive.py (KeepAlive.tick/run, record, ControlGate), db schema CurtailmentRow + göç 0005 (active_curtailments), ControlPolicy.dynamic_timeout_s/permanent_reminder_h, CommandRequest.until; collect içinde runner + keepalive aynı executor/gate ile
- Sonraki adımın kullanacağı: active_curtailments (device_id, mode, pct, refreshed_at, until, failures) → kontrol UI'da "aktif kısıtlamalar"; olay kodları keepalive_failed, forgotten_curtailment
- Çalıştır: uv run pytest -q tests/test_keepalive.py
- Karar: D-050
- Açık/sorun: inverter timeout'u cihazdan okunmuyor (policy'de 120 sn; ABB reg 504 ile aynı olmalı, pilotta doğrula)

### faz-4/02-yurutucu — tamam (2b865ce)
- Ne var: control/executor.py (Executor.execute, plan_for, DeviceRef, DeviceResult, ExecConfig), control/runner.py (CommandRunner.run/run_pending, target_devices, final_status), db/notify.Listener; transport broadcast (unit 0, yanıt beklenmez), profil `transport.broadcast_write`; onayda pg_notify('commands')
- Sonraki adımın kullanacağı: `Executor.execute(CommandType, params, mode, refs)`; worker COMMAND önceliği; keepalive için set_power dinamik varyantı yeniden yazılabilir
- Çalıştır: uv run pytest -q tests/test_executor.py
- Karar: D-049
- Açık/sorun: cihaz sonucu commands.result JSONB'de; ramp süresi profilden okunmuyor (sabit 90 sn tavan bekleme)
