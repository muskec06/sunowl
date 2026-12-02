# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-5/01-alarm-motoru
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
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
| [04b-kontrol-ui](steps/faz-4/04b-kontrol-ui.md) | tamam | 9319b1f |
| [05-audit](steps/faz-4/05-audit.md) | tamam | a039625 |
| [06-faz4-kapisi](steps/faz-4/06-faz4-kapisi.md) | tamam | c6d9ae9 |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### faz-4/06-faz4-kapisi — tamam (c6d9ae9)
- Ne var: scripts/gate_faz4.py (sim+collect+api, yetkisiz komut reddi, 350 inverter %30, keepalive, collector SIGKILL, audit zinciri), evals/faz4_gate.json; runner.dispatch_pending (cihaz kesişimine göre paralel/sıralı), DeviceResult.readback_s
- Sonuç: 350/350 doğrulandı 43,8 sn; broadcast gönderim+geri okuma ≤ 4,4 sn; keepalive 150 sn %30 tuttu; collector öldürülünce ilk yükselme 110 sn, tümü %100 153 sn; 10/10 audit zinciri tam
- Çalıştır: uv run python scripts/gate_faz4.py --json evals/faz4_gate.json (~6 dk)
- Karar: D-054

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
