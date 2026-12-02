# SunOwl ilerleme raporu — 2026-12-02 — Faz 4 faz sonu

## Özet
Faz 4 (güvenli kontrol) kapandı. Komutlar yalnız komut tablosundan geçiyor: dört göz onayı, yürütücü
(broadcast + cihaz bazında geri okuma + güç tavanı), dynamic keepalive, kontrol ekranı ve değiştirilemez audit.
Kapı gerçek süreçlerle (sim, collect, api) koştu ve tüm ölçütleri geçti. Tüm yazmalar yalnız simülatöre yapıldı.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 04b-kontrol-ui | 9319b1f | /control: hedef seçimi, ön ayarlar, önizlemeli onay penceresi, cihaz bazında ✔/✖ ilerleme |
| 05-audit | a039625 | audit_log yalnız ekleme (DB tetikleyicisi), giriş/rol olayları, filtreli liste + CSV ekranı |
| 06-faz4-kapisi | c6d9ae9 | 350 inverter kapısı; farklı cihazlara giden komutlar paralel yürütülür |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Python testleri (hızlı) | 162 geçti, 1 atlandı | 158 | yeşil |
| Web testleri (vitest) | 42 geçti | 35 | yeşil |
| 350 inverter %30, tümü doğrulandı | 43,8 sn | — | ≤ 90 sn |
| Broadcast gönderim + geri okuma (en kötü saha) | 4,4 sn | — | ≤ 10 sn |
| Keepalive ile tutma | 150 sn %30 (timeout 120 sn) | — | timeout'tan uzun |
| Collector SIGKILL → %100 | ilk yükselme 110 sn, tümü 153 sn | — | timeout sonunda |
| Yetkisiz komut reddi | 7/7 (giriş yok, izleyici, kendi onayı, operatör onayı, başka org) | — | tümü |
| Audit zinciri | 10/10 komut tam | — | eksiksiz |

## Yeni kararlar
- D-052: kontrol ekranı, ön ayarlar Yüksek %100 / Orta %60 / Düşük %30
- D-053: audit_log yalnız ekleme, admin'e özel liste/CSV
- D-054: komutlar cihaz kesişimine göre paralel/sıralı; kapı ölçütleri

## Riskler ve açık konular
- Inverter dynamic timeout'u (ABB reg 504) ve ramp süresi cihazdan okunmuyor → pilotta (Faz 10) doğrulanmalı
- Gerçek RS-485 hattında broadcast + 35 geri okuma süresi simülatörden uzun olabilir → pilot ölçümü
- Uzak dal wip/faz-2-api buradan silinemiyor → kullanıcı GitHub'dan silebilir

## Sıradaki
- Faz 5: 01-alarm-motoru, 02-alarm-merkezi, 03-bildirim, 04-faz5-kapisi
- Kullanıcıdan beklenen: bildirim kanalları (e-posta/SMS/Telegram) 03'te dış hizmet kararı gerektirebilir
