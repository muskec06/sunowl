# Sungrow SG CX — Modbus özeti

Kaynak: Sungrow "Communication Protocol of PV Grid-Connected String Inverters" [V1.1.53](https://shop.kpenergy.fi/globalassets/product-sheets/inverters/sungrow/130675/ti_20230117_communication-protocol-of--residential-and-commerical-pv-grid-connected-inverter_v1.1.53_en.pdf)
(2023-01-13), V1.1.37 ile de karşılaştırıldı (ek/19).
Profil: `sunowl/drivers/profiles/sungrow_sg_cx.yaml`. Adresler belgedeki gibi 1 tabanlı (protokol = adres − 1);
ölçümler giriş register'ı (FC04), ayarlar holding (FC03/FC06). 32 bit değerler **düşük word önce** (CDAB).
**Gerçek cihazda henüz denenmedi.** Modeller: SG30–110CX ve CX-P2 serisi; belgede "SG125CX" yok, SG125CX-P2 var.
Cihazda olmayan giriş 0xFFFF (işaretlide 0x7FFF) döner → boş değer.

## Bağlantı
- **WiNet-S** (inverter üstü dongle): Modbus TCP port 502, birim kimliği 1 (bazı yazılımlarda 2'den başlar).
  Tek istemci önerilir; istekler arası ≥ 100 ms, zaman aşımı 3 s. Tek istekte ≤ 100 register güvenli.
- **Logger1000/Logger3000:** port 502; birim kimliği = inverterin RS-485 adresi (logger web arayüzünde).
- Doğrudan RS-485: 9600 8N1, adres 1–247 → saha gateway'i üzerinden (tek kuyruk kuralı).
- Tanımsız aralıklar istisna döndürebilir; bloklar belge tablolarına göre bölündü.

## Okuma blokları
| Blok | FC | Başlangıç | Adet | Grup | İçerik |
| --- | --- | --- | --- | --- | --- |
| info | 04 | 4990 | 13 | static | SN (10), cihaz tipi, nominal güç (0,1 kW), çıkış tipi |
| run | 04 | 5003 | 43 | fast | günlük/toplam enerji, sıcaklık, MPPT1–3, DC güç, gerilim/akım, P, Q, PF, f, durum, arıza kodu |
| iso | 04 | 5071 | 1 | slow | izolasyon direnci (kΩ) |
| mppt4_8 | 04 | 5115 | 10 | slow | MPPT4–8 gerilim/akım |
| mppt9_12 | 04 | 5130 | 8 | slow | MPPT9–12 gerilim/akım (5125–5129 ayrılmış) |
| strings | 04 | 7013 | 24 | slow | string 1–24 akımı (0,01 A) |
| control | 03 | 5006 | 3 | slow | başlat/durdur, sınır anahtarı, sınır (%0,1) |

Toplam enerji 1 kWh çözünürlüklü (U32 kWh); günlük 0,1 kWh. String k → MPPT ⌈k/2⌉ (`"1A"` … `"12B"`).

## Durum ve alarm
- 5038 çalışma durumu (enum `work_state`): 0x0000 çalışıyor, 0x1400 bekleme, 0x8000 durduruldu, 0x5500 arıza …
- 5045 arıza kodu (enum `fault_code`, belge ek 3); 0 = yok. **Yalnız durum 0x5500 (arıza) veya 0x9100 (alarm) iken geçerli**:
  diğer durumlarda son arızayı tutar, bu yüzden 0 okunur (`alarms.valid_states`). Belgede "Alarm" olanlar uyarı, diğerleri kritik.
- 5000 cihaz tip kodu modele çevrilir (`device_type`).

## Kontrol
- **Güç sınırı:** 5007 = 0xAA (170) açar, 0x55 (85) kapatır; 5008 = yüzde × 10. Geri okuma: 5007 ve 5008.
  Sıfırlama = 5007 ← 0x55 (sınır kapalı → %100).
- **Dinamik/keepalive:** inverter tarafında geri dönüş zamanlayıcısı yok (Huawei ile aynı, D-074/D-075);
  güvenli mod devreye almada logger/inverter ayarıyla sağlanmalı, pilotta doğrulanmalı.
- **Uzaktan aç/kapa:** 5006 = 0xCF (207) başlat, 0xCE (206) durdur; geri okunur.
