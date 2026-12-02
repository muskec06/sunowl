# SunOwl — Proje Dokümanı

> Planlama: claude.ai sohbeti, 2 Aralık 2026. Plan değiştikçe bu dosya güncellenir.
> "SunOwl" çalışma adıdır (PlanOwl ailesi); marka sorgusu ürünleşme fazında yapılır.

## 1. Özet

SunOwl, GES sahalarındaki inverterleri, sayaçları ve sensörleri yerel ağ üzerinden
(Modbus TCP / RTU-over-TCP) okuyan, canlı izleyen, alarm üreten ve aktif gücü güvenli
şekilde kısıtlayan bir izleme-kontrol platformudur. Kısıtlama elle, zaman planıyla veya
EPİAŞ PTF fiyatına göre otomatik yapılır.

Temel tez: Türkiye'deki lisanssız GES sahiplerinin çoğu üretici bulutlarına (FusionSolar,
iSolarCloud, Aurora Vision vb.) dağılmış durumda, her marka ayrı ekran. Fiyata göre
kısıtlama gibi Türkiye'ye özgü işler (PTF, YEKDEM sonrası piyasa satışı) için yerel ve
markadan bağımsız bir araç yok. SunOwl tek ekran + yerel kontrol + Türk piyasası
entegrasyonu sunar.

## 2. İlk kullanıcı ve ölçek

| Kalem | Değer |
| --- | --- |
| Saha | 10 (GES01–GES10) |
| Inverter | 35/saha → 350 adet ABB TRIO-20.0/27.6-TL-OUTD (GT05 harita) |
| Kurulu güç | ~7–9,7 MW |
| Haberleşme | Saha başına 1 adet Modbus TCP→RTU gateway, RS-485, 19200 bps |
| Sunucu | Tek merkezi sunucu; gateway'lere LAN/VPN üzerinden erişim |
| Slave ID | Sahada string bazlı: 11–17, 21–27, 31–37, 41–47, 51–56 … |

Eski deneme scripti (abb_trio_modbus_test.py) referans değildir; sistem sıfırdan yazılır.
Ondan alınan yalnızca saha bilgisi: inverter adları, slave ID'ler, tag'ler (string1..5),
power_high/med/low ön ayarları.

## 3. Ürün kapsamı (modüller)

| Modül | Kapsam | Faz |
| --- | --- | --- |
| Drivers | Cihaz profilleri (YAML), codec'ler, ABB TRIO, sonra SunSpec ve diğer markalar | 0, 8 |
| Sim | Gerçekçi Modbus gateway + inverter simülatörü (geliştirme ve demo) | 0 |
| Collector | Gateway başına kuyruklu okuyucu, veri yazımı, haberleşme sağlığı | 1 |
| API | FastAPI, kimlik/rol, canlı akış (WebSocket) | 2 |
| Web | Filo, saha, inverter ekranları, grafikler | 3 |
| Control | Komut modeli, güvenli yazma, doğrulama, keepalive, audit | 4 |
| Alarms | Alarm motoru, alarm merkezi, Telegram/e-posta bildirimi | 5 |
| Curtail | Zaman planı, EPİAŞ PTF, kural motoru, kuru çalıştırma | 6 |
| Analytics | Enerji, performans, string izleme, PDF/Excel rapor | 7 |
| Multi-vendor | SunSpec, Huawei, Sungrow, Solis/Growatt/GoodWe, sayaçlar | 8 |
| Product | Çok kiracılık, kurulum paketi, lisans, yedekleme, gözlem | 9 |
| Pilot | Gerçek sahalarda kademeli geçiş | 10 |

## 4. Mimari

```
[GW GES01] ... [GW GES10]   (Modbus TCP→RTU, RS-485 zinciri, 35 inverter)
     │ tek TCP bağlantısı / gateway, istek kuyruğu
     ▼
[collector]  gateway worker'ları (asyncio) + sürücü katmanı (profil YAML)
     │ toplu INSERT          │ komut tablosunu dinler (LISTEN/NOTIFY)
     ▼                       ▼
[PostgreSQL + TimescaleDB]  ölçümler (hypertable), olaylar, komutlar, config, audit
     │
[api]  FastAPI: REST + WebSocket canlı akış, kimlik/rol, komut oluşturma
     │
[web]  React SPA (Türkçe/İngilizce, koyu tema, saha/inverter ekranları)

[scheduler]  zaman planı + EPİAŞ PTF → kısıtlama planı → komut tablosu
[notifier]   alarm → Telegram / e-posta
```

- Tek veritabanı: config, ölçüm ve komut aynı Postgres'te. 350 cihaz × 10 sn ≈ 35 satır/sn;
  Timescale için çok küçük yük. Mesaj kuyruğu (MQTT/NATS) şimdilik yok; Postgres
  LISTEN/NOTIFY yeterli. Uzak saha edge kurulumu ürünleşmede ele alınır (D-005).
- Süreçler ayrı: collector, api, scheduler, notifier. Collector çökerse API çalışır.
- Simülatör aynı Modbus protokolünü konuşur; collector simülatörü gerçek gateway'den ayırt
  etmez. Tüm uçtan uca testler simülatörle yapılır.

## 5. Haberleşme modeli

- RS-485 yarı çift yönlü: gateway başına aynı anda tek istek. 35 inverter × ~3 blok okuma
  ≈ 100 istek × 60–100 ms ≈ 6–10 sn/tur. Hedef tur süresi ≤ 15 sn.
- Okuma grupları: hızlı (durum, güç, gerilim; her tur), yavaş (enerji sayaçları, sıcaklık,
  izolasyon; 60 sn), statik (seri no, model, harita versiyonu; bağlanınca ve günde bir).
- Komutlar kuyruğa öncelikli girer (okumaların önüne geçer).
- Broadcast (slave 0) yazma: tüm sahaya tek çerçeve. Cevap gelmez → ardından her cihaz
  geri okunur. Acil kısıtlamada kullanılır.
- Hata yönetimi: cihaz başına ardışık hata sayacı, geri çekilme (backoff), "haberleşme yok"
  durumu; gateway erişilemezse tüm sahası "bilinmiyor" (0 değil).

## 6. Kontrol ve güvenlik

- Komut durum makinesi: istendi → (onay gerekirse) onaylandı → kuyrukta → gönderildi →
  doğrulandı | kısmen | başarısız | süresi doldu. Her geçiş audit log'a.
- İki adımlı onay: saha geneli ve kapatma (remote off) komutları ikinci onay ister.
- Geri okuma: yazmadan sonra setpoint register'ı ve çıkış gücü izlenir. ABB'de ramp
  varsayılanı 60 sn; arayüz "hedef" ve "gerçekleşen"i ayrı gösterir.
- Dynamic mode + keepalive (varsayılan): scheduler setpoint'i timeout'tan (2 dk) önce
  yeniler; yazılım/ağ düşerse inverter %100'e döner. "Permanent" mod site ayarıyla seçilir.
- Yetki: viewer (izler), operator (komut ister), admin (onaylar, config). Ürün için
  firma (org) izolasyonu.
- Hiçbir yazma koddan doğrudan yapılmaz; tek yol komut tablosu.

## 7. Kısıtlama otomasyonu (Türkiye'ye özgü)

- EPİAŞ Şeffaflık Platformu 2.0: PTF saatlik, gün öncesi yayınlanır (ertesi gün için öğleden
  sonra). Kimlik: giris.epias.com.tr CAS üzerinden TGT (2 saat geçerli), servis çağrılarında
  `TGT` başlığı. Fiyatlar önbelleğe alınır; API erişilemezse son plan veya güvenli varsayılan.
- Kural örnekleri: "PTF < eşik ise low", "PTF ≤ 0 ise %0", "09:00–17:00 arası pazar günü med",
  histerezis ve en az süre (sık aç-kapa yok).
- Plan önce "kuru çalıştırma"da üretilir: hangi saatte hangi setpoint, tahmini kayıp/kazanç.
  Otomatik uygulama site bazında açılır.
- Eşik ve kuralların ticari anlamı (YEKDEM, ikili anlaşma, mahsuplaşma) kullanıcıya göre
  değişir; yazılım yalnızca kuralı uygular, tavsiye vermez.

## 8. Cihaz profilleri (çok marka)

Profil = YAML: cihaz tipi, haberleşme (FC03/FC04, adres tabanı 0/1), okuma blokları,
noktalar (ad, adres, tip: u16/i16/u32/f32, word order, ölçek, birim, grup), durum/alarm
kod tabloları, kontrol yetenekleri (set_active_power %, dynamic/permanent, reset, on/off)
ve her yeteneğin yazma sırası.

Ortak nokta adları (normalize): `ac_power_w`, `ac_voltage_v`, `ac_current_a`,
`frequency_hz`, `dc{n}_power_w`, `dc{n}_voltage_v`, `dc{n}_current_a`, `energy_day_wh`,
`energy_total_wh`, `temp_inverter_c`, `iso_resistance_mohm`, `cos_phi`, `state`, `alarm`.
Arayüz ve analitik yalnızca normalize adları kullanır.

Önerilen marka sırası (Türkiye'de lisanssız GES'lerde yaygınlık ve açık register belgesine göre):
1. ABB/FIMER TRIO (mevcut filo) — Faz 0
2. SunSpec genel sürücüsü: SMA, Fronius, FIMER PVS, Kostal, SolarEdge gibi markaları tek sürücüyle kapsar
3. Huawei SUN2000 (SmartLogger / SDongle üzerinden Modbus TCP)
4. Sungrow (Modbus TCP/RTU, açık harita)
5. Solis, Growatt, GoodWe (profil olarak)
6. Enerji analizörü/sayaç: Entes, Janitza (saha çıkış gücü ve sınır kontrolü)
7. Işınım sensörü / meteoroloji istasyonu (PR hesabı için)
Liste ürünleşme öncesi müşteri görüşmeleriyle teyit edilir.

## 9. Ekranlar

| Ekran | İçerik |
| --- | --- |
| Filo genel bakış | 10 saha kartı/harita, anlık MW, günlük MWh, aktif alarm, kısıtlama durumu |
| Saha | 35 inverter ısı haritası (güç %, durum rengi), string grupları, gateway sağlığı |
| Inverter | Canlı değerler, MPPT1/2, sıcaklık, izolasyon, geçmiş grafikleri, olaylar |
| Alarm merkezi | Açık/kapanmış alarmlar, onaylama, filtre, bildirim kuralları |
| Kontrol | Ön ayarlar (high/med/low), saha/tag/inverter seçimi, onay, komut geçmişi |
| Kısıtlama planı | 24 saatlik PTF + setpoint zaman çizelgesi, kurallar, kuru çalıştırma |
| Raporlar | Günlük/aylık enerji, kayıp, kullanılabilirlik; PDF/Excel |
| Yönetim | Saha/gateway/cihaz tanımı, kullanıcılar, roller, audit log |

Tasarım: koyu tema öncelikli, kontrol odası ekranına uygun büyük sayılar, renk körü dostu
durum renkleri, mobilde okunur.

## 10. Yol haritası

| Faz | Ad | Kapı (bitti sayılır) |
| --- | --- | --- |
| 0 | Temel | Simülatör 10×35 çalışıyor; ABB profili simülatörden doğru okuyor |
| 1 | Toplayıcı | Sim filoda tur ≤ 15 sn, 24 saat (hızlandırılmış) veri kaybı yok |
| 2 | API | Uçlar + WebSocket + rol testleri yeşil |
| 3 | Web | Filo/saha/inverter ekranları sim verisiyle canlı |
| 4 | Kontrol | 350 inverteri sim'de hedef %X'e getir, doğrula, audit tam |
| 5 | Alarm | Sim'de enjekte edilen arızaların tamamı ≤ 1 tur içinde alarm |
| 6 | Kısıtlama | PTF kuralı kuru çalıştırmada doğru plan; keepalive testi |
| 7 | Analitik | Enerji raporu sim truth ile ±%0,5 |
| 8 | Çok marka | SunSpec + Huawei + Sungrow profilleri sim'de geçiyor |
| 9 | Ürün | Kurulum paketi temiz sunucuda tek komut; kiracı izolasyonu |
| 10 | Pilot | GES01 salt okuma → tüm sahalar → kontrol (kullanıcı onayıyla) |

## 11. Riskler

- RS-485 hattının gerçek yanıt süreleri bilinmiyor → Faz 10/01'de ölçülür, tur süresi ayarlanır.
- Gateway modeli bilinmiyor (eşzamanlı bağlantı, timeout davranışı) → pilotta tespit.
- "Active Power Control" ve "Remote on/off" inverter menüsünden açık olmalı → pilot
  kontrol listesinde.
- Word order (CDAB) eski scriptte sahada çalışmıştı; simülatör ve pilotta doğrulanır.
- EPİAŞ API erişim koşulları değişebilir → istemci arayüz arkasında, el ile fiyat girişi yedek.
