# Growatt MAX / MID — Modbus özeti

Profil: `sunowl/drivers/profiles/growatt_max.yaml`. Kaynak: "Growatt Inverter Modbus RTU Protocol" V1.24 (0–124
eski harita). Adresler 0 tabanlı; giriş FC04, holding FC03; 32 bit yüksek word önce. **Pilotta doğrulanmalı**;
yeni TL-X/TL3-X ailesi 3000+ haritasını kullanır (ayrı profil gerekir).

## Bağlantı
- RS-485 9600 8N1, adres 1–254 → saha gateway'i; ShineLAN-X / ShineMaster ile Modbus TCP 502 (birim = inverter adresi).
- Tek istekte ≤ 45 register (Growatt sınırı), istekler arası ≥ 100 ms → bloklar 11/23/18/4.

## Noktalar
0 durum (0 bekleme, 1 normal, 3 arıza), 1 PV güç (U32 0,1 W), 3–10 PV1/PV2 V/A/W, 35 Pac (U32 0,1 W), 37 f,
38–49 faz V/A, 53 günlük / 55 toplam enerji (U32 0,1 kWh), 93 sıcaklık, 104 düşüm modu, 105 arıza ana kodu, 110 uyarı.

## Kontrol
- Holding 3 "aktif güç oranı" (%), holding 0 aç/kapa (1 aç, 0 kapa); ikisi de geri okunur.
- **Holding yazmaları EEPROM'a gider**: periyodik yeniden yazma (dinamik/keepalive) cihazı yıpratır →
  profil yalnız **kalıcı** mod sunar; dinamik istek "desteklenmiyor" hatası verir (D-076). Bu sahalarda
  kısıtlama modu "permanent" seçilmeli; yazılım durursa sınır kalır (devreye almada bilinçli seçim).
