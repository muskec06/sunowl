# ABB TRIO-20.0/27.6-TL-OUTD — Modbus RTU özeti (GT05, Rev 1.6)

Kaynak: ref/abb-trio-gt05-rev1.6.pdf (açma; bu özet yeterli). Adresler PLC (1 tabanlı);
protokol adresi = PLC − 1. Seri: 19200 8N1 (AB sürümü varsayılanı). FC03, FC04, FC06, FC16;
FC06/FC16 broadcast destekli. İstisna kodları: 01, 02, 03, 04, 06.

## Float word order
IEEE754 float32, 2 register. Eski sahada çalışan script: düşük adres = DÜŞÜK word (CDAB).
0xFFFF/0xFFFF = desteklenmiyor → None. Simülatör ve pilotta doğrulanacak.

## Input registers (FC04) — okuma
| PLC | Adet | Nokta | Tip | Not |
| --- | --- | --- | --- | --- |
| 100 | 1 | Map start | u16 | Sabit 4370 (kimlik doğrulama) |
| 101 | 1 | Map size | u16 | Sabit 72 |
| 103 | 1 | Inverter adresi | u16 | |
| 104–109 | 6 | Seri no SN0–SN5 | ASCII | |
| 110–115 | 6 | Part no | ASCII | |
| 116 | 1 | Model | u16 | 89 'Y'=27.6-400, 121 'y'=20-400 |
| 117 | 1 | Ülke/şebeke std | u16 | 89 'Y' TURKEY HV, 116 't' TURKEY LV |
| 124 | 1 | Global state | u16 | Not 6 tablosu (6=Run, 25=Remote OFF) |
| 125 | 1 | Inverter state | u16 | Not 7 |
| 126–127 | 2 | DC/DC kanal 1–2 state | u16 | Not 8 |
| 128 | 1 | Alarm state | u16 | Not 9 (kod + E/W kodu) |
| 129–131 | 3 | Display/Comm/Fuse board var mı | u16 | 0/1 |
| 132 | 2 | Günlük enerji | f32 Wh | |
| 134–142 | 2×5 | Toplam/kısmi/hafta/ay/yıl enerji | f32 kWh | |
| 144 | 2 | Şebeke gerilimi (R faz-nötr) | f32 V | |
| 146 | 2 | Şebeke akımı | f32 A | |
| 148 | 2 | Şebeke gücü | f32 W | |
| 150 | 2 | Frekans | f32 Hz | |
| 152–156 | 2×3 | DC1 güç/gerilim/akım | f32 | |
| 158–162 | 2×3 | DC2 güç/gerilim/akım | f32 | |
| 164 / 166 | 2 | Inverter / booster sıcaklığı | f32 °C | |
| 168 | 2 | İzolasyon direnci | f32 MΩ | |
| 172 | 2 | Cos φ | f32 | |
| 250–252 | 3 | Aux harita: 8739 / 117 / 02 | u16 | |
| 308–309 | 2 | Comm board durum baytları | bit | 309: SD, SPD DC1/DC2/AC |
| 310–314, 369 | 6 | Fuse board durum baytları | bit | String arıza/dengesizlik |
| 315–323 | 2×5 | PT100, PT1000, AI1, AI2, NTC | f32 | Comm board girişleri |
| 325–347 | 2×12 | Fuse board string gerilimleri | f32 V | Board yoksa yok |
| 349–367 | 2×10 | String akımları 1A–2E | f32 A | String izleme (Faz 7) |
| 3650–3653 | 4 | Harita tipi 'G','T', major, minor | ASCII | |

Önerilen bloklar: 124–131 (8), 132–151 (20), 152–173 (22); yavaş: 104–123; opsiyonel 308–369.

## Holding registers (FC03/FC06) — kontrol
| PLC | Nokta | Değer | Not |
| --- | --- | --- | --- |
| 180 | Remote on/off | 0=on, 1=off | İnverterde fonksiyon açık olmalı |
| 181 | Alarm reset | 1 yaz → otomatik 0 | "Reset by-hand" açık olmalı |
| 190 / 503 | Ramp aralığı | Not 12 | Varsayılan 15 (4 sn adım) = 60 sn |
| 191 / 504 | Dynamic timeout | 0–250 dk, vars. 2 | Dynamic komut bu sürede yenilenmezse %100'e döner |
| 198 / 505 | Transient seçenekleri | Not 13 | 299=1 ise ayarlanabilir |
| 210 | Dynamic aktif güç % | 0–100 | Eski API |
| 212 | Permanent aktif güç % | 0–100 | Eski API |
| 215 | Permanent reset → %100 | 1 (toggle) | |
| 299 | Transient ayarlanabilir mi | 0/1 | Salt okunur |
| 300 | Heartbeat | +1/sn | Canlılık testi |
| 301 | Şebeke Q (f32 var; 0xFFFFFFFF = desteklenmiyor) | | Salt okunur; profilde `ac_reactive_power_var` (slow, ölçek −1) |
| 303–307 | V, P, I (f32) | | Salt okunur |
| 501 | 507/508/511/512 birimi | 0=‰, 1=% | |
| 502 | Aktif mod | 0=dynamic, 1=permanent | |
| 508 | Dynamic aktif güç | 0–100 % / 0–1000 ‰ | Yeni API |
| 512 | Permanent aktif güç | 0–100 % / 0–1000 ‰ | Yeni API |
| 515 | Aktif güç reset → %100 | 1 (toggle) | |
| 506 | Reaktif kontrol modu | 0 = PF sabit, 1 = Q sabit | |
| 507 / 511 | Dynamic / permanent Q (% PNOM, i16) | −80…80 (501=0 ise ‰) | Negatif = aşırı uyarmalı (kapasitif) |
| 509 / 513 | Dynamic / permanent PF (f32) | −1…−0,8 veya 0,8…1 | Negatif = kapasitif |
| 516 | Reaktif güç reset | 1 (toggle) | PF → 1 veya Q → 0 |
| 200–227 | Eski API reaktif (200/202 PF, 220/222 Q-PF, 225/227 Q %) | | Kullanılmıyor; yeni API 506–516 (D-095). Okunan Q işareti 🔬 ek/04b3 |

Karar (D-009): yeni API (501/502/508/512/515) birincil; eski (210/212/215) profil seçeneği.
Eski script ikisini birden yazıyordu; ürün bunu yapmaz.
