# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** ek/04a1-reaktif-izleme
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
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
| 10 | Pilot (gerçek sahalar) | 5 (+5 ek) | aktif |

## Faz 10 — Pilot (gerçek sahalar)

**Gerçek cihaz: her okuma/yazma adımı kullanıcının o oturumdaki açık onayıyla başlar (CLAUDE.md "Saha güvenliği").**

| Adım | Durum | Commit |
| --- | --- | --- |
| [ek/02-yazma-kilidi](steps/ek/02-yazma-kilidi.md) | tamam | 4da8ae7 |
| [ek/03-bakim-modu](steps/ek/03-bakim-modu.md) | tamam | fb11b48 |
| [ek/04a1-reaktif-izleme](steps/ek/04a1-reaktif-izleme.md) | bekliyor | |
| [ek/04a2-reaktif-arayuz](steps/ek/04a2-reaktif-arayuz.md) | bekliyor | |
| [01-salt-okuma-ges01](steps/faz-10/01-salt-okuma-ges01.md) | bekliyor | |
| [02-tum-sahalar-okuma](steps/faz-10/02-tum-sahalar-okuma.md) | bekliyor | |
| [03-tek-inverter-kontrol](steps/faz-10/03-tek-inverter-kontrol.md) | bekliyor | |
| [ek/04b-reaktif-kontrol](steps/ek/04b-reaktif-kontrol.md) | bekliyor | |
| [04-saha-kontrol](steps/faz-10/04-saha-kontrol.md) | bekliyor | |
| [05-otomatik-plan](steps/faz-10/05-otomatik-plan.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | tamam | 78ecf4b |
| [ek/01-marka-arayuz](steps/ek/01-marka-arayuz.md) (kullanıcı isteği) | tamam | 8ba493f |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Inter web fontu (@fontsource): mobil Lighthouse 93→79 (sınır 80) → sistem yazı tipi yığını (D-087)
- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### ek/03-bakim-modu — tamam (fb11b48)
- Ne var: alarms/maintenance.py (`Window`, `windows`, `matching`, `create_window`, `end_window`, `queue_end_summaries`), alarms/store.py (bakımda bildirim yok, `silenced`), notify.py (bitiş özeti tick'te), analytics (`planned_out_slots`, göç 0020), api/maintenance.py (GET/POST /maintenance, POST /maintenance/{id}/end), AlarmOut.maintenance; web: Alarm merkezi Bakım sekmesi (MaintenancePanel), alarm satırı ve saha sayfası rozeti; tests/test_maintenance.py
- Sonraki adımın kullanacağı: devreye almada `POST /maintenance {site_id, hours, reason}`; analitikte availability planlı duruşu dışlar
- Çalıştır: uv run pytest -q tests/test_maintenance.py
- Karar: D-091
- Açık/sorun: Bakım özeti ve Telegram metinleri yalnız Türkçe; gateway kapsamı UI'da gateway listesinden (health uç noktası)

### ek/02-yazma-kilidi — tamam (4da8ae7)
- Ne var: core/models.py (`Site.writes`=false varsayılan, `Gateway.writes` miras), collector/worker.py (`WritesLocked`, write() kuyruktan önce red), control/executor.py (yeniden deneme yok), control/service.py (`_unlocked` → 403), curtail/scheduler.py (`locked_skipped`), db/sync.py (audit `gateway.writes`), göç 0019; API `/sites` `locked_gateways`; web Kontrol uyarısı; tests/test_write_lock.py
- Sonraki adımın kullanacağı: `gateway.writes is True` = yazılabilir; gerçek saha config'i yazmadan `writes` vermemeli
- Çalıştır: uv run pytest -q tests/test_write_lock.py
- Karar: D-090
- Açık/sorun: test_sunspec_sim::test_poll_decodes_scaled_values yük altında ara sıra düşüyor (eskiden var, tek başına 5/5 geçiyor); kilitlenen hatta kalıcı sınır kalır (dinamik %100'e döner); yeni gateway eklenirken kilit açıksa ayrıca audit yok (yalnız değişiklik)

### faz-6/01b-epias-ptf — tamam (78ecf4b)
- Ne var: sunowl/prices/epias.py (`EpiasProvider`, `EpiasSecrets`, `parse_mcp`, `local_midnight`); CLI `prices fetch --provider epias [--watch]`; compose `prices` servisi; .env.example `SUNOWL_EPIAS_*`; tests/test_epias.py (MockTransport, ağ yok)
- Sonraki adımın kullanacağı: `EpiasProvider(EpiasSecrets())` → `PriceFetcher` (kaynak "epias"; elle giriş ezilmez)
- Çalıştır: uv run sunowl prices fetch --provider epias --day 2026-12-04 (hesap .env'de olmalı)
- Karar: D-088
- Açık/sorun: Canlı doğrulanmadı (hesap yok); fixture doküman şemasıyla sentetik; endDate=startDate aynı günün 24 saatini verdiği varsayıldı (ilk canlı denemede kontrol)
