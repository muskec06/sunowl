# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-0/02-alan-modeli
**Rapor sayacı:** 1/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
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
| [02-alan-modeli](steps/faz-0/02-alan-modeli.md) | bekliyor | |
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

### faz-0/01-iskelet — tamam (1652337)
- Ne var: pyproject.toml (uv, py3.12), sunowl/ + 10 alt paket, sunowl/cli.py (typer: sim/collect/api/bench 'henüz yok'), scripts/setup.sh (PG16 + sunowl_test), scripts/check.sh, CI, Dockerfile, deploy/docker-compose.yml
- Sonraki adımın kullanacağı: `sunowl.cli.app` (typer), test DB postgresql://sunowl:sunowl@localhost/sunowl_test
- Çalıştır: bash scripts/setup.sh && bash scripts/check.sh
- Karar: D-023 (ruff Türkçe karakter kuralları kapalı, check.sh)
- Açık/sorun: TimescaleDB apt'ta yok (uyarı ile devam, D-018)
