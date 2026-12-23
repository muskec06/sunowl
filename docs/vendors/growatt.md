# Growatt MAX / MID / MAC — Modbus özeti

Profil: `sunowl/drivers/profiles/growatt_max.yaml`. Kaynak: "Growatt Inverter Modbus RTU Protocol II"
[V1.24](https://www.amosplanet.org/wp-content/uploads/2023/06/Growatt-Inverter-Modbus-RTU-Protocol_II-V1_24-English.pdf), V1.39 (2024-04-16) ile de karşılaştırıldı (ek/20). Arıza metinleri:
[MAX 100-150KTL3-X LV kılavuzu](https://b2b.offgridtec.com/media/product_attachements/Growatt_MAX_100-150KTL3-X-LV_Manual.pdf) (200+). Protokol belgesi 105/112 kodlarının listesini vermez;
kılavuzdaki numaralarla aynı olduğu varsayıldı, pilotta doğrulanacak. **Gerçek cihazda henüz denenmedi.**
TL-X / TL3-XH ailesi 3000+ haritasını kullanır (ayrı profil gerekir).

## Bağlantı
- RS-485 9600 8N1, adres 1–254 → saha gateway'i; ShineLAN-X / ShineMaster ile Modbus TCP 502.
- İstekler arası **≥ 850 ms** (profilde `min_interval_ms`; belgenin şartı). 35 inverterli hatta bir hızlı tur en az 30 sn sürer.
- Tek istekte ≤ 125 register; blok 124/125 sınırını aşamaz. Adresler 0 tabanlı, giriş FC04, holding FC03, yüksek word önce.

## Noktalar
0 durum, 1 PV güç, 3–34 PV1–8 V/A/W, 35 Pac, 37 f, 38–47 faz V/A, 53 günlük / 55 toplam enerji (0,1 kWh), 93 sıcaklık,
104 düşüm nedeni, 105 arıza, 112 uyarı ana kodu (uyarı alarmı), 143–173 string 1–16 akımı, 200 izolasyon (kΩ), 232 Q.
MPPT 9 ve üstü (875+, yalnız MAX-X LV / 1500 V) okunmaz.

## Kontrol
- Holding 3 aktif güç oranı (%; 255 = sınırsız, 100 olarak gösterilir), holding 0 aç/kapa. Hepsi geri okunur.
- Holding 2 = 0 (varsayılan): 3 kaydedilmez, sonraki açılışta ilk değere döner → **dinamik** mod. 2 = 1: kaydedilir → **kalıcı** mod.
  2 yalnız değeri farklıysa yazılır. Sıfırlama 100'ü kaydeder; eski kalıcı sınır geri gelmez (D-108, D-076'yı değiştirir).
- Haberleşme kesilince zaman aşımı yoktur: dinamik sınır inverter yeniden açılana kadar sürer.
