# Sayaç ve sensör profilleri — özet

Cihaz türü profilde (`meta.kind`) ve fleet config'te (`kind`) aynı olmalı: `inverter` (varsayılan), `meter`, `weather`.
Sayaç/sensör kısıtlama hedefi, günlük enerji özeti, akran performansı, saha güç toplamı ve düşük performans
alarmına girmez (D-077). Haberleşme alarmı tüm cihazlarda çalışır.

## İşaret kuralı
Sayaçta `ac_power_w` **pozitif = şebekeye veriş (ihracat)**. Analizörler tüketimi pozitif ölçer; profillerde
`scale: -1`. Akım trafoları ters bağlıysa sahaya özel profil kopyası (scale +1) gerekir — devreye almada kontrol.

## Janitza UMG 604-PRO / 96RM ailesi (`janitza_umg`)
Kaynak (ek/22): "Modbus address list and formulary" — [UMG 604-PRO](https://assets.janitza.com/ce18jq9ih0x6/d052b9d04bf01ab4aeb03c/b2dd607ab83dbe66c89e6f49e570a715/janitza-mal-umg604pro-en.pdf) (07/2025),
[UMG 96RM-E](https://shop.fortop.co.uk/files/janitza-mal-umg96rme-en_10663765058446.pdf) (01/2023), [UMG 96RM-P/-PN/-CBM](https://choicetech.com.br/wp-content/uploads/2026/06/UMG-96RM-P-Modbus-Address-List.pdf) (07/2022). 19000 bloğu üçünde aynı. **Gerçek cihazda denenmedi.**
FC03, float32 big-endian, trafo oranları cihazda uygulanmış: 19000–19004 faz gerilimleri, 19012–19016 akımlar, 19026 toplam P,
19042 toplam Q (+ endüktif), 19044 cosφ L1 (cihazda − = ihracat; bizde +), 19050 frekans, 19076 verilen Wh.
- **Çekilen enerji 19062 + 19064 + 19066** (faz sayaçları, her tarifede çalışır). 19068 604-PRO ve 96RM-P/-PN/-CBM'de yalnız tarife 1'i
  sayar; kullanılırsa çekiş eksik, reaktif ceza oranı olduğundan yüksek çıkar (D-110). Fazların bir kısmı verirken diğeri
  çekerse toplam, üç faz net sayaçtan biraz büyük olabilir.
- float32 sayaç 1 GWh'te 64 Wh, 10 GWh'te 1 kWh adımla artar; günlük enerji için yeterli.
- Akım yönü tersse cihaz menüsünden düzeltilir. Modbus TCP 502 veya RS-485; 604-PRO'nun RS-485'i 2 stop bit kullanır.

## Entes MPR-3xS / MPR-4xS (`entes_mpr`)
Kaynak: [Entes MPR-3/4 Register Table, 27.10.2023](https://www.entes.eu/uploads/files/1698405282-20231027%20%20MPR-3_4_Series_Register_Table.pdf);
1.3.6 ve öncesi yazılımın [eski tablosunda](https://www.entes.com.tr/uploads/files/MPR-3-4-Series-Modbus-Tablo_1.3.6_ve_oncesi.pdf)
kullandığımız adresler aynı. FC03, 0 tabanlı, yüksek word önce.
0/2/4 faz gerilimleri (u32 0,1 V), 14/16/18 akımlar (u32 mA), 24 frekans (0,01 Hz), 38 toplam P (float W), 56 toplam Q
(float var), 82 cosφ L1 (i32 0,001), 216 alınan / 236 verilen Wh (**u64**).

## Entes MPR-60S / MPR-63 (`entes_mpr60`)
Farklı harita: 4000H (16384) bloğu, 32 bit, trafo oranları uygulanmış. Kaynak:
[MPR-63 register tablosu](https://www.enteselektronik.com/uploads/files/MPR63_Register_Table.pdf) ve
[MPR-60S kılavuzu v1.78](https://www.enteselektronik.com/uploads/files/MPR60S_Series_User_Manual.pdf).
Enerji sayaçları cihaz menüsündeki "E.Unit" ayarına göre kWh ya da MWh'tir; profil ayarı 016CH'den (0 kilo, 1 mega)
okur, okunamazsa enerji boş kalır (1000 kat hata yazılmaz). Ayar değişirse en geç 1 dakikada algılanır.

## Entes devreye alma
- CT/VT oranları **cihazda** girilir; ekrandaki güç ile izleme aynı olmalı.
- İşaret: cihazda "−" = ihracat (MPR-60S kılavuzu). MPR-4x tablosu yönü yazmıyor, "import/export" ayrımından aynı kabul
  edildi. Üretim varken `ac_power_w` negatif görünüyorsa akım trafoları terstir.
- Varsayılan haberleşme ayarını (hız, parite, adres) cihaz menüsünden gateway ile eşleştirin.

## Işınım sensörü — IMT Si-RS485…-MB (`irradiance_sensor`)
Kaynak: [IMT Modbus Specification](https://imt-technology.com/fileadmin/docs/en/products/Si-RS485_Modbus_SPEC_EN.pdf)
(firmware 1.51–2.03). FC04, fabrika ayarı 9600 8N1, adres 1. 0 ışınım (0,1 W/m²), 3 rüzgâr (0,1 m/s; anemometre yoksa 0),
5 hücre ve 6 dış sıcaklık (0,1 °C, **ofset −100**; 0 = sensör yok → boş). 5/6 için firmware ≥ 1.52 gerekir; daha eskisinde
yalnız sıcaklıklar okunamaz. Başka marka sensör ayrı profil ister. Düzlem içi (POA) montaj varsayılır.

## Simülatör
`sim_fleet(..., meter="janitza_umg", sensor="irradiance_sensor")` her sahaya slave 200 (sayaç) ve 201 (sensör)
ekler. Sim sayaç = sahadaki sim inverterlerin toplamı × (1 − %1,5 kayıp); sensör = sim ışınım modeli.
