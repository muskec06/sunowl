# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-0/05a-simulator-okuma
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-0-ara](reports/2026-12-02-faz-0-ara.md)
**Tamamlanan fazlar:** yok

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | aktif |
| 1 | Toplayıcı | 6 | bekliyor |
| 2 | API | 5 | bekliyor |
| 3 | Web arayüzü | 6 | bekliyor |
| 4 | Güvenli kontrol | 6 | bekliyor |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 0 — Temel

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-iskelet](steps/faz-0/01-iskelet.md) | tamam | 1652337 |
| [02-alan-modeli](steps/faz-0/02-alan-modeli.md) | tamam | a6bf03f |
| [03-cihaz-profili](steps/faz-0/03-cihaz-profili.md) | tamam | ed1d833 |
| [04-abb-trio-profil](steps/faz-0/04-abb-trio-profil.md) | tamam | b57b7ad |
| [05a-simulator-okuma](steps/faz-0/05a-simulator-okuma.md) | bekliyor | |
| [05b-simulator-kontrol](steps/faz-0/05b-simulator-kontrol.md) | bekliyor | |
| [06-eski-config-aktarim](steps/faz-0/06-eski-config-aktarim.md) | bekliyor | |
| [07-faz0-kapisi](steps/faz-0/07-faz0-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/faz-0.md'ye)

### faz-0/04-abb-trio-profil — tamam (b57b7ad)
- Ne var: sunowl/drivers/profiles/abb_trio_gt05.yaml (5 blok, 81 nokta, 4 durum/alarm tablosu, 5 yetenek + legacy varyantlar), codec.identity_mismatches, tests/fixtures/abb_trio_dump.yaml
- Sonraki adımın kullanacağı: sim, profildeki noktaları `encode_point` ile register'a yazar; holding 300 heartbeat, 501/502/508/512/515, 180/181 davranışı
- Çalıştır: uv run pytest -q tests/test_abb_trio.py
- Karar: D-025 (CDAB, kWh→Wh, tablolar Aurora'dan)
- Açık/sorun: Not 6–9 tabloları ve reset_active_power geri okuması (512=100) PDF/pilotta doğrulanmalı; örnek filo profili artık abb_trio_gt05

### faz-0/03-cihaz-profili — tamam (ed1d833)
- Ne var: sunowl/drivers/profile.py (Profile, Block, Point, Capability.select, load_profile/load_profiles), codec.py (decode_point, encode_point, decode_block, resolve_step_value), points.py (normalize ad sözlüğü, check_point_name)
- Sonraki adımın kullanacağı: profiles/<id>.yaml, `transport.address_base: 1` (PLC adresleri), `default_fc: 4`; holding noktaları `fc: 3` (blok gerekmez); enum etiketleri YAML'da tırnaklı ("Off"/"On" bool olur)
- Çalıştır: uv run pytest -q tests/test_codec.py tests/test_profile.py
- Karar: D-024 (profil şeması, x_ öneki, varyantlar)
- Açık/sorun: 32-bit tamamı 0xFFFF → None her zaman; 16-bit için yalnız nan_values

### faz-0/02-alan-modeli — tamam (a6bf03f)
- Ne var: sunowl/core/models.py (Fleet, Org, Site, Gateway, Device, Presets, CurtailMode, GatewayProtocol; frozen, extra=forbid), sunowl/core/fleet.py (load_fleet, parse_fleet, FleetConfigError, sim_fleet, dump_fleet)
- Sonraki adımın kullanacağı: `load_fleet(path, known_profiles=None)` — None ise sunowl/drivers/profiles/*.yaml adları; örnek filo profil adı `abb_trio` (04'te bu adla dosya)
- Çalıştır: uv run pytest -q tests/test_fleet.py
- Karar: sim filosu GES0n → 127.0.0.1:15020+n; examples/fleet.example.yaml sim_fleet() çıktısıyla test ile eşit tutulur
