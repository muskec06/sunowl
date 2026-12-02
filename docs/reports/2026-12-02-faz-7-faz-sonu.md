# SunOwl ilerleme raporu — 2026-12-02 — Faz 7 faz sonu

## Özet
Faz 7 (analitik ve rapor) kapandı. Enerji, kısıtlama kaybı, kullanılabilirlik ve akran performansı günlük
rollup'ta; aylık saha raporu PDF/Excel olarak iniyor ve e-postayla otomatik gidiyor; string izleme alarm ve
ızgara ile hazır. Kapının ilk koşusu tasarım yayılımını (DC/AC oranı) arıza sanan 8 yanlış pozitif buldu;
performans her inverterin kendi tabanına göre ölçülecek şekilde düzeltildi (D-071).

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 04a-rapor-uretimi | c8caac4 | Günlük/aylık saha raporu: PDF (WeasyPrint), Excel, indirme API'si |
| 04b-rapor-eposta | e41ff0e | Rapor e-postası outbox'la, tekrar göndermeme, yeniden deneme |
| 05-faz7-kapisi | (bu commit) | Bir aylık sim: enerji vs truth, 5 zayıf inverter, kendi tabanına göre performans |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Aylık enerji hatası (2 saha) | %0,0000 / %0,0001 (cihaz maks %0,003) | — | ±%0,5 |
| Enjekte zayıf inverter | 5/5 listede, yanlış pozitif 0 (ilk koşu: 8) | — | 5/5, 0 |
| Tek kötü gün inverteri | oran 0,989, işaretlenmedi | — | işaretlenmez |
| Rollup süresi | 70 inverter × 30 gün 13 sn | — | — |
| Python / web testleri | 221 / 55 geçti | 215 / 55 | yeşil |

## Yeni kararlar
- D-069: Rapor yalnız rollup + alarm olaylarından; HTML→PDF, Excel 4 sayfa
- D-070: Rapor e-postası outbox, send_at 07:00, idempotent anahtar
- D-071: Performans inverterin kendi 30 günlük tabanına göre (D-067 değişti)

## Riskler ve açık konular
- İlk günden zayıf inverter tabanla yakalanmaz → cihaz başına DC kWp bilgisiyle normalizasyon (Faz 8/9)
- Gerçek SMTP, EPİAŞ hesabı (ertelendi) → kullanıcı; fuse board bit anlamları → pilot
- rollup/reports/scheduler/notify servisleri docker-compose'da yok → Faz 9

## Sıradaki
- Faz 8 (çok marka): docs/steps/faz-8 adımları
