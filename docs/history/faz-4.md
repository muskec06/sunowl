# Eski devir notları

### faz-4/01-komut-modeli — tamam (3a734fa)
- Ne var: sunowl/control/commands.py (CommandType, Status, TRANSITIONS, Target, CommandRequest, needs_approval, check_approver, deadline), control/service.py (create_command, approve, reject, cancel, advance, expire_due, load_policy), core/models.ControlPolicy (Fleet.control), göç 0004 (commands hedef/mod/onay alanları, orgs.settings)
- Sonraki adımın kullanacağı: `advance(session, cmd, Status.QUEUED|SENT|VERIFIED|PARTIAL|FAILED, data=...)`; approved komutları `status='approved'` ile seç; `cmd.target`, `cmd.mode`, `cmd.params["pct"]`
- Çalıştır: uv run pytest -q tests/test_commands.py
- Karar: D-048
- Açık/sorun: cihaz bazlı sonuç (partial için) ayrı tabloda tutulmalı → 02'de
