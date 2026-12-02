# GoodWe DT / SMT — Modbus özeti

Profil: `sunowl/drivers/profiles/goodwe_dt.yaml` (**yalnız izleme**). Kaynak: GoodWe ARM Modbus protokolü
(çalışma verisi 30100+). Holding FC03, protokol adresi, 32 bit yüksek word önce. **Pilotta doğrulanmalı.**

## Bağlantı
- RS-485 9600 8N1, adres varsayılan 247 → saha gateway'i; WiFi/LAN kit Modbus TCP 502 (bazı sürümler yalnız UDP 8899
  "AA55" protokolü sunar — bu durumda gateway üzerinden RS-485 kullanılmalı).
- Tek blok: 30100–30146 (47 register).

## Noktalar
30103–30108 PV1–3 V/A (0,1), 30115 hat gerilimi, 30118–30123 faz V/A (0,1), 30124 f (0,01 Hz), 30127 P (S32 W),
30129 çalışma modu (0 bekleme, 1 normal, 2 hata, 4 kontrol), 30130 hata kodları (U32 bit alanı), 30132 uyarı,
30141 sıcaklık (0,1 °C), 30142 günlük (0,1 kWh), 30143 toplam enerji (U32 0,1 kWh).

## Kontrol
Kamuya açık haritada bu aile için belgelenmiş aktif güç sınırı yok → profilde kontrol yeteneği yok (adım kuralı).
Kısıtlama gereken sahada GoodWe "export limit" / SEC1000 gibi saha kontrolörü değerlendirilmeli (Faz 10).
