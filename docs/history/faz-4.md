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
