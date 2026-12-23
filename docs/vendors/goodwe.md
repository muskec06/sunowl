# GoodWe DT / SDT — Modbus özeti

Profil: `sunowl/drivers/profiles/goodwe_dt.yaml` (**yalnız izleme**). Holding FC03, protokol adresi (30100+), 32 bit yüksek
word önce. **Üretici belgesiyle karşılaştırılamadı** (ek/20: belge açık olarak indirilemiyor). Adresler sahada kullanılan açık kaynak
[goodwe](https://github.com/marcelblijleven/goodwe/blob/master/goodwe/dt.py) kütüphanesinin DT ailesiyle aynı. MT/SMT ve eski DT düşük adresli farklı bir harita kullanıyor
olabilir; bu modellerde belge görülmeden kullanılmaz.

## Bağlantı
- RS-485 9600 8N1, adres varsayılan 247 → saha gateway'i; WiFi/LAN kit Modbus TCP 502 (bazı sürümler yalnız UDP 8899
  "AA55" protokolü sunar — bu durumda gateway üzerinden RS-485 kullanılmalı).
- Tek blok: 30100–30146 (47 register).

## Noktalar
30103–30110 PV1–4 V/A (0,1), 30115 hat gerilimi, 30118–30123 faz V/A (0,1), 30124 f (0,01 Hz), 30127 P (S32 W),
30129 çalışma modu (0 bekleme, 1 normal, 2 hata, 4 kontrol), 30130 hata kodları (U32 bit alanı), 30132 uyarı,
30135 Q (S32 var), 30141 sıcaklık, 30142 soğutucu sıcaklığı (0,1 °C), 30144 günlük (0,1 kWh), 30145 toplam enerji (U32 0,1 kWh).

## Kontrol
Kütüphanedeki 40327/40328/40336 şebekeye verilen gücün (ihracat) sınırıdır ve sahada hata verdiği bildirilmiş; kullanılmaz.
Kamuya açık haritada bu aile için belgelenmiş aktif güç sınırı yok → profilde kontrol yeteneği yok (adım kuralı).
Kısıtlama gereken sahada GoodWe "export limit" / SEC1000 gibi saha kontrolörü değerlendirilmeli (Faz 10).
