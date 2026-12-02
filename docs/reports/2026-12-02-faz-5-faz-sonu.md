# SunOwl ilerleme raporu — 2026-12-02 — Faz 5 faz sonu

## Özet
Faz 5 (alarm ve bildirim) kapandı. Alarm motoru collector içinde çalışıyor, alarmlar olay tablosunda yaşam
döngüsüyle (açık → onaylı → kapalı) tutuluyor, alarm merkezi ekranı ve Telegram/e-posta bildirimi (outbox) hazır.
Kapı 50 rastgele arızayla geçti; ilk koşu kök neden eksikliğini (tek arıza → 3 alarm) ortaya çıkardı, düzeltildi.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 01-alarm-motoru | 8924ba6 | Profil kodları, haberleşme, akran medyanı, izolasyon, sıcaklık; gece bastırma, histerezis |
| 02-alarm-merkezi | 174f61d | Filtreli alarm listesi, onay ve not (audit'li), filo kartında kritik sayısı |
| 03-bildirim | e1a17da | Outbox + `sunowl notify`: kurallar, sessiz saatler, günlük özet, yeniden deneme |
| 04-faz5-kapisi | 03e7e73 | 50 arıza kapısı; kök neden bastırma |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Python testleri (hızlı) | 182 geçti, 1 atlandı | 162 | yeşil |
| Web testleri (vitest) | 46 geçti | 42 | yeşil |
| Arıza → alarm (50 arıza) | 50/50 zamanında | — | hepsi ≤ 1 tur |
| Gecikme p50 / maks | 8,1 / 19,2 sn (maks: haberleşme kaybı, 2 tur) | — | 12 sn (haberleşme 22 sn) |
| Yanlış alarm | 0/50 (%0); ilk koşuda %44 | — | ≤ %2 |
| Bildirim | 100/100 gönderildi, bekleyen 0 | — | tümü |

## Yeni kararlar
- D-055: Alarm motoru collector içinde, olaylar tablosunda kind=alarm, 10 dk içinde dönen alarm aynı satır
- D-056: Alarm merkezi API/ekran; onay ve not audit'e
- D-057: Bildirim outbox deseni, `sunowl notify`, gizli bilgiler .env'de
- D-058: Kök neden önce; kapı bütçesi (haberleşme kaybı 2 tur)

## Riskler ve açık konular
- Gerçek Telegram bot token / SMTP hesabı yok; yalnız sahte kanal ve mock ile test edildi → kullanıcı karar verecek
- İzolasyon ve sıcaklık arızaları simülatörde yok (yalnız birim testte) → Faz 8'de sim genişletilebilir
- Kapıda 15 dk düşük performans bekleme süresi 0'a çekildi (zamanlayıcı birim testte doğrulandı)

## Sıradaki
- Faz 6: 01-epias-ptf, 02-zaman-plani, 03-kural-motoru, 04-plan-ekrani, 05-kuru-calistirma, 06-kapı
- Kullanıcıdan beklenen: EPİAŞ Şeffaflık hesabı (.env) — 01 kayıtlı örnek yanıtlarla yapılabilir; Telegram/SMTP bilgisi
