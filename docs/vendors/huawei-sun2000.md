# Huawei SUN2000 — Modbus özeti

Kaynak: Huawei "SUN2000 MODBUS Interface Definitions" (V3.x). Profil: `sunowl/drivers/profiles/huawei_sun2000.yaml`.
Adresler protokol adresidir (0 tabanlı), tüm okumalar FC03, 32 bit değerler big-endian (ABCD).
Ofsetler kamuya açık tanımdan alındı; **pilotta (Faz 10) gerçek cihazla doğrulanmalı**.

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
| status | 32000 | 11 | fast | durum 1–3, alarm 1–3 bit alanları |
| ac | 32064 | 27 | fast | giriş gücü, gerilimler, akımlar, P, Q, PF, f, verim, sıcaklık, izolasyon, durum, arıza kodu |
| energy | 32106 | 10 | fast | toplam (U32, kWh×100), günlük (32114) |
| strings | 32016 | 40 | slow | PV1–PV20 gerilim (I16 ×10) / akım (I16 ×100) |
| limit | 40125 | 1 | slow | aktif güç yüzde sınırı (I16 ×10) |

String adlandırma: PVk → `string{k}`, MPPT = ⌈k/2⌉ (`"1A"`, `"1B"`, … `"10B"`). Modelin string sayısı
(30071) daha azsa kullanılmayan girişler 0 A okunur ("boşta").

## Durum ve alarm
- 32089 cihaz durumu (enum `device_status`): 0x0200 şebekeye bağlı, 0xA000 ışınım yok, 0x0300 arıza, 0x0301 komutla kapalı …
- 32090 arıza kodu (alarm kimliği, enum `fault_code`); 0 = yok. Önem: Huawei "major" → kritik, "minor" → uyarı,
  "warning" → bilgi/uyarı (profilde `alarms.warning/info`).
- 32008–32010 alarm bit alanları `x_alarm1..3` olarak saklanır (ayrıntı için ileride bit tablosu).

## Kontrol
- **Güç sınırı:** 40125 = yüzde × 10 (I16), geri okuma aynı register. Sıfırlama: 1000 (%100).
- **Dinamik/keepalive (D-007):** bu register'ın inverter tarafında geri dönüş zamanlayıcısı yok. "Dinamik" mod
  periyodik yeniden yazmadır; yazılım durursa sınır kalır. Güvenlik için devreye almada inverterin "iletişim
  kesilince güvenli mod" (communication disconnection fail-safe, süre + %100/kapalı) ayarı yapılmalı ve pilotta
  doğrulanmalı (D-074).
- 40200 (başlat) / 40201 (durdur) yalnız yazılır, geri okunamaz; komut tablosunun geri okuma kuralı yüzünden
  profilde uzaktan aç/kapa yok (durum register'ıyla doğrulama ileride).
- 40118 PF / 40122 Q/S, 40126 sabit kW sınırı (U32 ×1000) — kullanılmıyor.
