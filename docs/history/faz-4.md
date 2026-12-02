# Eski devir notları

### faz-4/01-komut-modeli — tamam (3a734fa)
- Ne var: sunowl/control/commands.py (CommandType, Status, TRANSITIONS, Target, CommandRequest, needs_approval, check_approver, deadline), control/service.py (create_command, approve, reject, cancel, advance, expire_due, load_policy), core/models.ControlPolicy (Fleet.control), göç 0004 (commands hedef/mod/onay alanları, orgs.settings)
- Sonraki adımın kullanacağı: `advance(session, cmd, Status.QUEUED|SENT|VERIFIED|PARTIAL|FAILED, data=...)`; approved komutları `status='approved'` ile seç; `cmd.target`, `cmd.mode`, `cmd.params["pct"]`
- Çalıştır: uv run pytest -q tests/test_commands.py
- Karar: D-048
- Açık/sorun: cihaz bazlı sonuç (partial için) ayrı tabloda tutulmalı → 02'de

### faz-4/02-yurutucu — tamam (2b865ce)
- Ne var: control/executor.py (Executor.execute, plan_for, DeviceRef, DeviceResult, ExecConfig), control/runner.py (CommandRunner.run/run_pending, target_devices, final_status), db/notify.Listener; transport broadcast (unit 0, yanıt beklenmez), profil `transport.broadcast_write`; onayda pg_notify('commands')
- Sonraki adımın kullanacağı: `Executor.execute(CommandType, params, mode, refs)`; worker COMMAND önceliği; keepalive için set_power dinamik varyantı yeniden yazılabilir
- Çalıştır: uv run pytest -q tests/test_executor.py
- Karar: D-049
- Açık/sorun: cihaz sonucu commands.result JSONB'de; ramp süresi profilden okunmuyor (sabit 90 sn tavan bekleme)

### faz-4/03-keepalive — tamam (11fac25)
- Ne var: control/keepalive.py (KeepAlive.tick/run, record, ControlGate), db schema CurtailmentRow + göç 0005 (active_curtailments), ControlPolicy.dynamic_timeout_s/permanent_reminder_h, CommandRequest.until; collect içinde runner + keepalive aynı executor/gate ile
- Sonraki adımın kullanacağı: active_curtailments (device_id, mode, pct, refreshed_at, until, failures) → kontrol UI'da "aktif kısıtlamalar"; olay kodları keepalive_failed, forgotten_curtailment
- Çalıştır: uv run pytest -q tests/test_keepalive.py
- Karar: D-050
- Açık/sorun: inverter timeout'u cihazdan okunmuyor (policy'de 120 sn; ABB reg 504 ile aynı olmalı, pilotta doğrula)

### faz-4/04a-kontrol-api — tamam (f379fd4)
- Ne var: sunowl/api/commands.py: POST /commands, /commands/preview, /commands/{id}/approve|reject|cancel, GET /commands?status&site_id&device_id&limit&before_id, GET /commands/{id}, GET /curtailments?site_id; runner.target_devices(session, org_id, target)
- Sonraki adımın kullanacağı: CommandOut (status, result.devices[id].ok/error/readback/power_w), PreviewOut (devices, nominal_kw, limit_kw, needs_approval, mode), CurtailmentOut
- Çalıştır: uv run pytest -q tests/test_api_commands.py
- Karar: D-051; adım 04 → 04a/04b bölündü; ara rapor 2026-12-02-faz-4-ara

### faz-4/05-audit — tamam (a039625)
- Ne var: göç 0006 (audit_log tetikleyicileri, ix_audit_log_org_ts), sunowl/db/audit.audit(), api/audit.py (GET /audit?actor&action&target&from&to&limit&before_id, GET /audit.csv), giriş/rol/kullanıcı olayları; web src/audit/AuditPage.tsx (/audit, yalnız admin menüsü)
- Sonraki adımın kullanacağı: kapıda komut zinciri audit'te `target=command:<id>` ile doğrulanır
- Çalıştır: uv run pytest -q tests/test_audit.py
- Karar: D-053
- Açık/sorun: çıkış (logout) ve token yenileme kaydedilmiyor

### faz-4/04b-kontrol-ui — tamam (9319b1f)
- Ne var: apps/web/src/control/ControlPage.tsx (NewCommand, Tracker, Pending, Curtailments, History), control/api.ts (useCommands, useCommand, usePreview, useCommandAction, PRESETS, FINAL); /control rotası + menü; i18n control.*
- Sonraki adımın kullanacağı: komut geçmişi listesi (GET /commands) audit ekranına bağlanabilir; Tracker cihaz sonucu result.devices
- Çalıştır: cd apps/web && pnpm exec vitest run src/control
- Karar: D-052
- Açık/sorun: "until" (planlanan bitiş) alanı UI'da yok; canlı ilerleme WS değil yoklama


## Faz 4 — Güvenli kontrol

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-komut-modeli](../steps/faz-4/01-komut-modeli.md) | tamam | 3a734fa |
| [02-yurutucu](../steps/faz-4/02-yurutucu.md) | tamam | 2b865ce |
| [03-keepalive](../steps/faz-4/03-keepalive.md) | tamam | 11fac25 |
| [04a-kontrol-api](../steps/faz-4/04a-kontrol-api.md) | tamam | f379fd4 |
| [04b-kontrol-ui](../steps/faz-4/04b-kontrol-ui.md) | tamam | 9319b1f |
| [05-audit](../steps/faz-4/05-audit.md) | tamam | a039625 |
| [06-faz4-kapisi](../steps/faz-4/06-faz4-kapisi.md) | tamam | c6d9ae9 |
