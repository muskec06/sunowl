# SunOwl ilerleme raporu — 2026-12-02 — Faz 0 faz sonu

## Özet
Faz 0 (Temel) tamamlandı. Profil tabanlı tek seferlik okuyucu 10×35 simülatör filosunun 350 inverterinin
hepsinden kimlik + hızlı blokları okudu; 5250 değerin tamamı sim truth ile eşleşti (CDAB f32 dahil).
Ara rapordan bu yana simülatör (okuma, kontrol, hata enjeksiyonu) ve eski config içe aktarımı eklendi.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 05a-simulator-okuma | 71fad16 | Profil tabanlı sim inverter, PV fiziği, kendi asyncio Modbus TCP gateway sunucusu, truth JSONL |
| 05b-simulator-kontrol | b09c7bf | Ramp, dynamic timeout→%100, reset, remote off, broadcast; 6 hata tipi + kontrol portu |
| 06-eski-config-aktarim | 0096865 | Toleranslı inverters.json içe aktarıcı, preset/uyarı/tekrar slave raporu |
| 07-faz0-kapisi | 6b028fe | 350/350 cihaz truth ile eşleşti; slow test olarak kalıcı |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Test sayısı / durum | 97 hızlı + 1 slow / yeşil | 79 / yeşil | yeşil |
| Kapı: eşleşen cihaz | 350/350 (5250 değer) | - | 350/350 |
| Kapı: 1400 istek, 40 ms hat gecikmesi | 5,9 sn (10 gateway paralel) | - | - |
| Gateway başına eşzamanlı istek | 1 | - | 1 |

## Yeni kararlar
- D-026: sim Modbus sunucusu kendi asyncio kodumuz; pymodbus yalnız istemci
- D-027: sim fiziği zamanın saf fonksiyonu; profilde `sim:` bölümü
- D-028: sim kontrol semantiği `sim.control`; JSON-satır hata enjeksiyon portu
- D-029: eski inverters.json toleranslı içe aktarma; hata varsa dosya yazılmaz

## Riskler ve açık konular
- ABB not 6–9 tabloları, CDAB ve reset/timeout sonrası register davranışı → Faz 10'da PDF/pilotla teyit
- Eski inverters.json gerçek formatı bilinmiyor → kullanıcı Faz 10'da dosyayı verince içe aktarıcı teyit
- TimescaleDB konteynerde yok → Faz 1 şeması düz PostgreSQL ile, Timescale isteğe bağlı (D-018)
- pymodbus 3.16 istemci API'si değişken (device_id) → lock dosyası sürümü sabitliyor

## Sıradaki
- Faz 1: 01 gateway worker, 02 okuma planlayıcı, 03 veritabanı şeması, 04 yazıcı
- Kullanıcıdan beklenen: yok
