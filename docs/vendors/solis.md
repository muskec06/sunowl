# Solis (Ginlong) üç faz — Modbus özeti

Profil: `sunowl/drivers/profiles/solis_3p.yaml` (50–136 kW). Kaynak: Solis "RS485_MODBUS Communication Protocol"
[Ver18](https://www.haiercondizionatori.it/media/12153/d-1/t-file/RS485_MODBUS-PV-Grid-Connected-Inverter.pdf); 2020-05-27 sürümüyle de karşılaştırıldı (ek/20). **Gerçek cihazda henüz denenmedi.**
Şebeke bağlantılı inverter 3xxx tablosunu kullanır; 33xxx/43xxx hibrit modellerindir (ek/20'ye kadar yanlışlıkla o kullanılıyordu).

## Bağlantı
- RS-485 9600 8N1 (adres 1–247) → saha gateway'i; ya da Solis data logger (S2-WL-ST/S3) Modbus TCP 502.
- Belgedeki adres hatta bir eksiğiyle gider (3071 → 3070); yalnız 35000 olduğu gibi. FC04 ölçüm, FC03/06 ayar, 32 bit yüksek word önce.
- İstekler arası **≥ 300 ms** (profilde `min_interval_ms`), tek istekte ≤ 50 register.
- İnverter DC beslemelidir: gece kapanır ve yanıt vermez; gece çevrimdışı alarmı üretilmez.

## Noktalar
3005 P (S32 W), 3007 DC güç, 3009 toplam enerji (U32 kWh), 3015 günlük (0,1 kWh), 3034–3039 faz V/A, 3042 sıcaklık,
3043 f, 3044 durum/arıza (ek 1), 3030 alt kod, 3056 Q, 3092 izolasyon (kΩ), 3301–3320 string akımı, 3500+/3530+ MPPT V/A.
5–50 kW modellerde MPPT değerleri 3022–3029'dadır; o modeller için ayrı profil gerekir.

## Kontrol
- Güç sınırı: 3070 = 0xAA aç / 0x55 kapat; 3052 = yüzde × 100. Geri okuma: ikisi de. Aç/kapa: 3007 = 0xBE / 0xDE.
- 3069 bit 0 = 0 iken (varsayılan) sınır kaydedilmez, inverter kapanınca kalkar. 1 yapmak flash'ı yıpratır (< 10 000
  yazma), bu yüzden 3069'a yazılmaz ve yalnız **dinamik** mod sunulur (D-108). Haberleşme kesilince zaman aşımı yoktur.
- Alarm: 3044 durum kodu (0–3 normal; 0xF0xx ve 0x20xx çoğu uyarı, 0x10xx kritik).
