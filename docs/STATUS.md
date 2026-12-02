# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-9/01a-org-yonetimi-izolasyon
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-8-faz-sonu](reports/2026-12-02-faz-8-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73), Faz 6 (f1cab3d), Faz 7 (250a39e), Faz 8 (e829502)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | tamam |
| 6 | Kısıtlama otomasyonu | 6 | tamam (01b ertelendi) |
| 7 | Analitik ve rapor | 7 | tamam |
| 8 | Çok marka | 8 | tamam |
| 9 | Ürünleşme | 7 | aktif |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 9 — Ürünleşme

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-org-yonetimi-izolasyon](steps/faz-9/01a-org-yonetimi-izolasyon.md) | bekliyor | |
| [01b-totp-2fa](steps/faz-9/01b-totp-2fa.md) | bekliyor | |
| [02-kurulum-paketi](steps/faz-9/02-kurulum-paketi.md) | bekliyor | |
| [03-yedekleme-gozlem](steps/faz-9/03-yedekleme-gozlem.md) | bekliyor | |
| [04-lisans](steps/faz-9/04-lisans.md) | bekliyor | |
| [05-edge-secenegi](steps/faz-9/05-edge-secenegi.md) | bekliyor | |
| [06-faz9-kapisi](steps/faz-9/06-faz9-kapisi.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

(henüz yok)
