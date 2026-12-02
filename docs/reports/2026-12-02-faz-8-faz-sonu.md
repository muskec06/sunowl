# SunOwl ilerleme raporu — 2026-12-02 — Faz 8 faz sonu

## Özet
Faz 8 kapısı geçti: tek sim sahada 7 inverter markası + Janitza sayaç + ışınım sensörü (26 cihaz, 5 gateway)
gerçek süreçlerle (sim, collect, api) okunuyor, aynı ekran uç noktalarında görünüyor ve kontrol ediliyor.
Belgelenmiş dinamik sınırı olan 5 marka doğrulandı; Growatt (yalnız kalıcı) ve GoodWe (yalnız izleme) cihaz
bazında gerekçeli reddedildi, sayaç/sensör hiç hedeflenmedi.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 04-diger-inverterler | b48fbfb | Solis, Growatt (kalıcı mod), GoodWe (izleme) profilleri |
| 05a-sayac-sensor-surucu | 9ad9738 | Cihaz türü (inverter/meter/weather), Janitza, Entes, ışınım sensörü, sim sayaç/sensör |
| 05b-saha-cikis-pr | ed93bfb | site_daily: sayaç ihracat/ithalat, POA ışınımı, PR; özet/rapor/web KPI |
| 06-faz8-kapisi | (bu commit) | scripts/gate_faz8.py, evals/faz8_gate.json |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Test sayısı / durum | Python 246, web 56, yeşil | 234 / 56 | yeşil |
| Kapı: çevrimiçi / eksik nokta | 26/26 / 0 | — | tamamı |
| Inverter gücü API ↔ sim | en fazla %0,57 | — | ≤ %3 |
| Saha gücü (inverter toplamı) / gerçek | 1226,5 / 1233,3 kW | — | ±%3 |
| Sayaç ihracatı | 1208,2 kW (≈ toplam × 0,985) | — | ±%3 |
| Saha geneli %40 dinamik komut | 24 hedef, 37 s, 5 marka doğrulandı | — | ≤ 90 s |
| Sıfırlama sonrası %100 (ABB rampası dahil) | 36 s | — | ≤ 120 s |
| Huawei arıza → alarm ("Şebeke kaybı") | 8 s | — | ≤ 60 s |
| Profil sayısı | 10 (7 inverter, 2 sayaç, 1 sensör) | 4 | ≥ 6 |

## Yeni kararlar
- D-076: Growatt yalnız kalıcı mod (EEPROM); Solis anahtar+değer; GoodWe yalnız izleme.
- D-077: Cihaz türü; kısıtlama/rollup/akran/saha toplamı yalnız inverter; sayaçta pozitif = ihracat.
- D-078: site_daily ve PR = E/(P_STC·H); P_STC = sites.dc_kwp.
- D-079: Karışık markalı RS-485 hattında broadcast yapılmaz (tek profil + tüm slave şartı); kapı sahası koordinatsız.

## Riskler ve açık konular
- Tüm marka ofsetleri belgeden/bellekten (Entes doğrulanmadı) → Faz 10 pilotta cihaz başına doğrulama listesi.
- Huawei/Sungrow/Solis'te inverter tarafı geri dönüş yok; Growatt yalnız kalıcı → devreye almada güvenli mod ayarı.
- Alarm motorunun gece testi gerçek saati kullanır; sim farklı saatte koşarken alarmlar bastırılır (kapıda koordinatsız site).
- Kapıdaki site_daily değerleri 2 dakikalık veriden (anlamsız; PR/kayıp doğruluğu tam günlük birim testinde: sayaç ≈ toplam × 0,985 ±%1).
- Analitik ekranında PR sütunu ve cihaz listesinde tür ayrımı yok (Faz 9 ürünleşmede).

## Sıradaki
- Faz 9: 01-cok-kiracili, 02-kurulum-paketi, 03-yedekleme-gozlem, 04-lisans.
- Kullanıcıdan beklenen: yok (EPİAŞ hesabı ve Telegram/SMTP ertelendi; lisans adımında ürün kararı gerekebilir).
