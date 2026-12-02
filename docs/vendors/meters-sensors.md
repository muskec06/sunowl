# Sayaç ve sensör profilleri — özet

Cihaz türü profilde (`meta.kind`) ve fleet config'te (`kind`) aynı olmalı: `inverter` (varsayılan), `meter`, `weather`.
Sayaç/sensör kısıtlama hedefi, günlük enerji özeti, akran performansı, saha güç toplamı ve düşük performans
alarmına girmez (D-077). Haberleşme alarmı tüm cihazlarda çalışır.

## İşaret kuralı
Sayaçta `ac_power_w` **pozitif = şebekeye veriş (ihracat)**. Analizörler tüketimi pozitif ölçer; profillerde
`scale: -1`. Akım trafoları ters bağlıysa sahaya özel profil kopyası (scale +1) gerekir — devreye almada kontrol.

## Janitza UMG 604 / 96RM (`janitza_umg`)
FC03, float32 big-endian, "sık kullanılan değerler" bloğu 19000–19077: 19000–19004 faz gerilimleri,
19012–19016 akımlar, 19026 toplam P, 19042 toplam Q, 19044 cosφ L1, 19050 frekans, 19068 alınan Wh, 19076 verilen Wh.
Modbus TCP 502 (UMG 604) veya RS-485 (96RM, adres 1).

## Entes MPR-4x / MPR-6x (`entes_mpr`)
**Doğrulanmadı:** ofsetler yaygın Entes MPR düzenine göre yazıldı (FC03, 32 bit yüksek word önce); pilot öncesi
cihazın kendi Modbus tablosuyla karşılaştırılmalı (Faz 10). Enerji 0,1 kWh çözünürlük.

## Işınım sensörü (`irradiance_sensor`)
Genel RS-485 sensör (ör. IMT Si-RS485TC): FC04 0 ışınım (0,1 W/m²), 1 modül sıcaklığı, 2 ortam sıcaklığı
(i16 0,1 °C), 3 rüzgâr (0,1 m/s, varsa). Düzlem içi (POA) montaj varsayılır; PR hesabı 05b'de.

## Simülatör
`sim_fleet(..., meter="janitza_umg", sensor="irradiance_sensor")` her sahaya slave 200 (sayaç) ve 201 (sensör)
ekler. Sim sayaç = sahadaki sim inverterlerin toplamı × (1 − %1,5 kayıp); sensör = sim ışınım modeli.
