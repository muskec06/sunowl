# SunOwl ilerleme raporu — 2026-12-02 — Faz 6 faz sonu

## Özet
Faz 6 (kısıtlama otomasyonu) kapandı; yalnız 01b-epias-ptf EPİAŞ hesabı beklediği için ertelendi.
Zaman planı + PTF kademeli kurallar tek plan motorunda birleşiyor, scheduler kiralamalı dynamic komutlarla
uyguluyor, plan ekranı ve kuru çalıştırma hazır. Canlı sim kapısında runner'ın gerçek saat kullanması
(hızlandırılmış zamanda komutların hemen süresinin dolması) bulundu ve düzeltildi.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 06a-plan-dogrulama | 3fd029d | 7 gün × 350 cihaz plan, bağımsız referansla 0 fark |
| 06b-faz6-kapisi | (bu commit) | 24 saat canlı sim: plan = inverter, scheduler durunca %100'e dönüş |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Plan karşılaştırması | 235 200 dilim, 0 fark | — | 0 |
| Canlı sim örnekleri | 75 600, yanlış 0 (35 tolerans içi) | — | 0 yanlış |
| Kontrol sahası (GES03) sapma | %0 | — | %0 |
| Komutlar | 9/9 verified | — | tümü |
| Scheduler durunca %100'e dönüş | 14 dk (70 inverter) | — | ≤ 25 dk |

## Yeni kararlar
- D-065: Runner enjekte saati her yerde kullanır; kapı parametreleri (60×, 15 dk timeout, 300 sn kiralama)

## Riskler ve açık konular
- 01b-epias-ptf ertelendi: EPİAŞ Şeffaflık hesabı yok; kapılar sentetik sim fiyatıyla → kullanıcı
- Telegram/SMTP gerçek hesap yok (ertelendi)
- Tatil listesi için arayüz yok (orgs.settings.holidays elle)

## Sıradaki
- Faz 7: 01-enerji, 02-performans, 03-string-izleme, 04-raporlar, 05-faz7-kapisi
- Kullanıcıdan beklenen: EPİAŞ hesabı ve bildirim kanalları (ertelendi)
