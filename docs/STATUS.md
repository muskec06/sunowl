# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-0/03-cihaz-profili
**Rapor sayacı:** 2/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** yok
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
| [03-cihaz-profili](steps/faz-0/03-cihaz-profili.md) | bekliyor | |
| [04-abb-trio-profil](steps/faz-0/04-abb-trio-profil.md) | bekliyor | |
| [05a-simulator-okuma](steps/faz-0/05a-simulator-okuma.md) | bekliyor | |
| [05b-simulator-kontrol](steps/faz-0/05b-simulator-kontrol.md) | bekliyor | |
| [06-eski-config-aktarim](steps/faz-0/06-eski-config-aktarim.md) | bekliyor | |
| [07-faz0-kapisi](steps/faz-0/07-faz0-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/faz-0.md'ye)

### faz-0/02-alan-modeli — tamam (a6bf03f)
- Ne var: sunowl/core/models.py (Fleet, Org, Site, Gateway, Device, Presets, CurtailMode, GatewayProtocol; frozen, extra=forbid), sunowl/core/fleet.py (load_fleet, parse_fleet, FleetConfigError, sim_fleet, dump_fleet)
- Sonraki adımın kullanacağı: `load_fleet(path, known_profiles=None)` — None ise sunowl/drivers/profiles/*.yaml adları; örnek filo profil adı `abb_trio` (04'te bu adla dosya)
- Çalıştır: uv run pytest -q tests/test_fleet.py
- Karar: sim filosu GES0n → 127.0.0.1:15020+n; examples/fleet.example.yaml sim_fleet() çıktısıyla test ile eşit tutulur

### faz-0/01-iskelet — tamam (1652337)
- Ne var: pyproject.toml (uv, py3.12), sunowl/ + 10 alt paket, sunowl/cli.py (typer: sim/collect/api/bench 'henüz yok'), scripts/setup.sh (PG16 + sunowl_test), scripts/check.sh, CI, Dockerfile, deploy/docker-compose.yml
- Sonraki adımın kullanacağı: `sunowl.cli.app` (typer), test DB postgresql://sunowl:sunowl@localhost/sunowl_test
- Çalıştır: bash scripts/setup.sh && bash scripts/check.sh
- Karar: D-023 (ruff Türkçe karakter kuralları kapalı, check.sh)
- Açık/sorun: TimescaleDB apt'ta yok (uyarı ile devam, D-018)
