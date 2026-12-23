# GoodWe DT / SDT — Modbus özeti

Profil: `sunowl/drivers/profiles/goodwe_dt.yaml` (**yalnız izleme**). Kaynak: "GoodWe Modbus Protocol of Inverter, Grid-tied G3 series (Customer
Version)" ([PDF](https://github.com/marcelblijleven/goodwe/files/13872838/GoodWe.grid-tied.DNSG3.MSG3.XSG3.SDTG3.series.Modbus.protocal-customer.version.pdf)), ek/21'de karşılaştırıldı. Belgenin başlığı tek faz der, tablosu üç faz satırlarını da içerir;
dosya adı DNS/MS/XS/SDT G3. **Gerçek cihazda henüz denenmedi.** MT / SMT / SDT G2 için ayrı belge var ve harita farklı olabilir;
o belge görülmeden kullanılmaz. PV4 ve 30142 yalnız açık kaynak [goodwe](https://github.com/marcelblijleven/goodwe/blob/master/goodwe/dt.py) kütüphanesinden.

## Bağlantı
- RS-485 9600 8N1, adres varsayılan 247 → saha gateway'i; WiFi/LAN kit Modbus TCP 502 (bazı sürümler yalnız UDP 8899
  "AA55" protokolü sunar — bu durumda gateway üzerinden RS-485 kullanılmalı).
- Tek blok: 30100–30146 (47 register).

## Noktalar
30103–30110 PV1–4 V/A (0,1), 30115 hat gerilimi, 30118–30123 faz V/A (0,1), 30124 f (0,01 Hz), 30127 P (U32 W),
30129 çalışma modu (0 bekleme, 1 normal, 2 hata, 3 şebekeden ayrık, 4 öz test), 30130 hata kodları (U32 bit alanı), 30132 uyarı,
30135 Q (S32 var), 30141 sıcaklık, 30142 soğutucu sıcaklığı (0,1 °C), 30144 günlük (0,1 kWh), 30145 toplam enerji (U32 0,1 kWh).

## Alarm
30130'daki 32 bit ayrı ayrı alarm üretir (belge tablo 8-2-2); bit 16 (fan) uyarı, diğerleri kritik. Belgede "TBD" olanlar "Tanımsız arıza".

## Kontrol: yalnız izleme (D-109)
- Belgenin tablosunda güç sınırı 40480 (% 0–100) var, ama **belge kendisiyle çelişiyor**: yazma örnekleri tablonun 1000 fazlasını
  kullanıyor (ihracat anahtarı tabloda 40327, örnekte 0xA16F = 41327; saat 40313 / 41313). Yazma adresi kesinleşmeden yazılmaz.
- 40480 okunur ve gösterilir (0xFFFF = ayarlanmamış → boş). Pilotta okunan değer anlamlıysa kontrol eklenebilir.
- Cihaz yalnız FC03 ve FC16 kabul eder. Sınırın flash'a yazılıp yazılmadığı belgede yok.
- Aç/kapa (40330/40331) geri okunamaz; 40327/40328/40336 ihracat sınırıdır.
