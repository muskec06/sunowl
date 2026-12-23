# Huawei SUN2000 — Modbus özeti

Kaynak: Huawei "Solar Inverter Modbus Interface Definitions" sayı 05 ([2023-02-16](https://forum.iobroker.net/assets/uploads/files/1701437283987-solar-inverter-modbus-interface-definitions.pdf)),
sayı 01 (2019-10-31) ile de karşılaştırıldı (ek/19). Profil: `sunowl/drivers/profiles/huawei_sun2000.yaml`.
Adresler protokol adresidir (0 tabanlı), tüm okumalar FC03, 32 bit değerler big-endian (ABCD).
Kullandığımız adres, tip ve ölçekler belgeyle aynı; **gerçek cihazda henüz denenmedi**. SUN2000-115KTL-M2 belgenin model
listesinde yok (50KTL-M3 ve 100KTL-M1 var).

## Bağlantı
- **SDongle (WLAN-FE):** Modbus TCP port 502; FusionSolar uygulamasında "Modbus TCP: Enable (Unrestricted)"
  açılmalı. Aynı anda az bağlantı kabul eder → gateway başına tek bağlantı kuralı (CLAUDE.md) şart.
  Bağlandıktan sonra ilk istekten önce ~1 s bekle; istekler arası ≥ 50 ms; zaman aşımı 3–5 s.
  Inverter birim kimliği genelde 1 (SDongle'a takılı inverter); kaskad RS-485 inverterler kendi adresleriyle.
- **SmartLogger 3000:** port 502; her inverter SmartLogger'daki "Comm. address" ile okunur; birim 0 SmartLogger'ın
  kendisidir. SmartLogger'da "Modbus TCP: Enable (unlimited)" ve istemci IP beyaz listesi gerekebilir.
- Tanımsız register aralığına uzanan okuma istisna (0x02) döndürür: bloklar yalnız tanımlı aralıkları kapsar.
- Tek istekte en fazla 125 register.

## Okuma blokları
| Blok | Başlangıç | Adet | Grup | İçerik |
| --- | --- | --- | --- | --- |
| info | 30000 | 35 | static | model adı (15), SN (10), PN (10) |
| rating | 30070 | 7 | static | model kimliği, string/MPPT sayısı, Pn, Pmax (U32, kW×1000) |
| alarms | 32008 | 3 | fast | alarm 1–3 bit alanları |
| state1, state2 | 32000, 32002 | 1, 3 | slow | durum 1–3 bit alanları (32001 tanımsız) |
| ac | 32064 | 27 | fast | giriş gücü, gerilimler, akımlar, P, Q, PF, f, verim, sıcaklık, izolasyon, durum, arıza kodu |
| energy_total, energy_day | 32106, 32114 | 2, 2 | fast | toplam ve günlük (U32, kWh×100); aradaki adresler tanımsız |
| strings | 32016 | 40 | slow | PV1–PV20 gerilim (I16 ×10) / akım (I16 ×100) |
| limit | 40125 | 1 | slow | aktif güç yüzde sınırı (I16 ×10) |

String adlandırma: PVk → `string{k}`, MPPT = ⌈k/2⌉ (`"1A"`, `"1B"`, … `"10B"`). Modelin string sayısı
(30071) daha azsa kullanılmayan girişler 0 A okunur ("boşta").

## Durum ve alarm
- 32089 cihaz durumu (enum `device_status`): 0x0200 şebekeye bağlı, 0xA000 ışınım yok, 0x0300 arıza, 0x0301 komutla kapalı …
- 32090 arıza kodu (alarm kimliği, enum `fault_code`); 0 = yok. Önem: Huawei "major" → kritik, "minor" → uyarı,
  "warning" → bilgi/uyarı (profilde `alarms.warning/info`).
- 32008–32010 alarm bitleri (belge tablo 5-1, 48 alarm) ayrı ayrı alarm üretir (`alarms.bits`): string kaybı, optimizer
  gibi uyarılar arıza koduna (32090) düşmeden buradan görülür.

## Kontrol
- **Güç sınırı:** 40125 = yüzde × 10 (I16), geri okuma aynı register. Sıfırlama: 1000 (%100).
- **Dinamik/keepalive (D-007):** bu register'ın inverter tarafında geri dönüş zamanlayıcısı yok. "Dinamik" mod
  periyodik yeniden yazmadır; yazılım durursa sınır kalır. Güvenlik için devreye almada inverterin "iletişim
  kesilince güvenli mod" (communication disconnection fail-safe, süre + %100/kapalı) ayarı yapılmalı ve pilotta
  doğrulanmalı (D-074).
- **Pilotta denenecek (D-107):** 42019 "komut geçerlilik süresi" (U32 sn, 0–86400, 0 = süresiz) belgede 2019'dan beri var.
  Süre dolunca sınır kalkıyorsa D-007'deki "yazılım durursa %100'e dön" davranışı Huawei'de cihazda sağlanabilir.
  Belge süre sonunda ne olduğunu yazmıyor; denenmeden kullanılmaz. 42405 = güvenli moddaki güç sınırı (kW).
- 40200 (başlat) / 40201 (durdur) yalnız yazılır, geri okunamaz; komut tablosunun geri okuma kuralı yüzünden
  profilde uzaktan aç/kapa yok (durum register'ıyla doğrulama ileride).
- 40118 PF / 40122 Q/S, 40126 sabit kW sınırı (U32 ×1000) — kullanılmıyor.
