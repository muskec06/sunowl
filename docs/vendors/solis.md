# Solis (Ginlong) üç faz — Modbus özeti

Profil: `sunowl/drivers/profiles/solis_3p.yaml`. Kaynak: Solis "RS485 MODBUS Communication Protocol".
Adresler kablodaki protokol adresi: 33xxx giriş register'ı (FC04), 43xxx holding (FC03/FC06); 32 bit yüksek word önce.
Ofsetler belgeden/bellekten; **pilotta (Faz 10) doğrulanmalı**.

## Bağlantı
- RS-485 9600 8N1 (adres 1–99) → saha gateway'i; ya da Solis data logger (S2-WL-ST/S3) Modbus TCP 502.
- İnverter DC beslemelidir: **gece kapanır ve yanıt vermez** — çevrimdışı alarmı gece beklenir (alarm motoru gece kuralı).
- İstekler arası ≥ 100 ms; tek istekte ≤ 50 register önerilir (bloklar 47'ye kadar).

## Noktalar
33029 toplam enerji (U32 kWh), 33035 günlük (0,1 kWh), 33049–33056 DC1–4 V/A (0,1), 33057 DC güç (U32 W),
33073–33078 faz gerilim/akım (0,1), 33079 P (S32 W), 33081 Q, 33093 sıcaklık (0,1 °C), 33094 f (0,01 Hz),
33095 durum (3 = üretim, 0x10xx arıza kodları), 33116–33119 arıza bit alanları, 33121 çalışma durumu.

## Kontrol
- Güç sınırı: 43070 = 0xAA aç / 0x55 kapat; 43052 = yüzde × 100. Geri okuma: ikisi de.
- Aç/kapa: 43007 = 0xBE (190) aç, 0xDE (222) kapat; geri okunur.
- Geri dönüş zamanlayıcısı yok (D-074 ilkesi: iletişim kaybı güvenli modu inverter/logger ayarı).
- Alarm: 33095 durum kodu alarm noktası olarak kullanılır (0–3 ve uzaktan kapalı normal).
