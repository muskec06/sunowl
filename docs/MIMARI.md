# SunOwl — Mimari ve mimari kararlar

Güncelleme: 2026-12-03 (Faz 9 sonu). Her kararın tek satırlık kaydı docs/DECISIONS.md'de; bu doküman kararları
konularına göre gruplayıp nedenleriyle birlikte bir arada anlatır. Özellik durumu: docs/OZELLIKLER.md.

## 1. Bağlam

- Ne yapar: Güneş santrali (GES) filolarını izleyen ve kontrol eden, birden çok inverter markasını destekleyen bir
  SCADA platformu.
- İlk müşteri: 10 saha × 35 ABB TRIO inverter. Her saha bir Modbus TCP→RTU gateway arkasında, RS-485 zincirinde.
- Hedef: Ürünleştirip satmak. Kurulum tek sunucuda veya sahada edge olarak yapılabilir; yapı çok kiracılı.
- En önemli kalite özelliği güvenlik. Yazılım ne kadar hatalı olursa olsun santral kısıtlı kalmamalı ve cihaza
  denetimsiz yazma yapılmamalı.

## 2. Genel yapı

```
 [Gateway GES01] … [Gateway GES10]        Modbus TCP→RTU, RS-485 zinciri (saha başına 35 cihaz)
        │  gateway başına tek TCP bağlantısı + tek istek kuyruğu (komutlar öncelikli)
        ▼
 ┌──────────────── collector (saha başına asyncio worker'ları) ─────────────────┐
 │  sürücü katmanı (profil YAML / codec) → okuma planlayıcı → ölçüm yazıcı       │
 │  alarm motoru · komut yürütücü (runner) · keepalive · sağlık izleme           │
 └───────────────┬──────────────────────────────────▲───────────────────────────┘
                 │ COPY + upsert, NOTIFY 'live'     │ LISTEN 'commands'
                 ▼                                  │
 ┌──────────────────────── PostgreSQL 16 (+ isteğe bağlı TimescaleDB) ───────────┐
 │ config (org/saha/gateway/cihaz) · ölçüm · device_status · komut · kısıtlama   │
 │ alarm · bildirim outbox · fiyat · kural · rapor · audit (yalnız ekleme)       │
 │ nabız · lisans                                                                │
 └──▲──────────▲───────────▲────────────▲───────────▲───────────▲────────────────┘
    │          │           │            │           │           │
  [api]   [schedule]   [rollup]     [notify]    [reports]   [backup]
 FastAPI   plan →      enerji/      e-posta/    PDF/XLSX    pg_dump +
 REST+WS   komutlar    günlük       Telegram    e-posta     doğrulama
    │
  [web]  Caddy (TLS, /api vekili) + React SPA (PWA, TR/EN)
```

Kararlar: D-003, D-004, D-005, D-006, D-019, D-082.

## 3. Mimari ilkeler

| # | İlke | Neden | Karar |
| --- | --- | --- | --- |
| 1 | **Tek veritabanı, mesaj kuyruğu yok.** Süreçler arası iletişim PostgreSQL üzerinden: LISTEN/NOTIFY ve tablolar. | 350 cihazda yük yaklaşık 35 satır/sn. Ek altyapı işletme maliyeti getirir. | D-004, D-005 |
| 2 | **Ayrı süreçler, tek imaj.** Her süreç bir CLI alt komutu (`sunowl collect`, `api`, `schedule`…). | Collector çökse de API çalışmaya devam eder. Dağıtım basit kalır. | D-019 |
| 3 | **RS-485 hattında aynı anda tek istek.** Gateway başına tek bağlantı ve tek kuyruk; paralellik yalnızca sahalar arasında. | Seri hat fiziksel olarak tek konuşmacıya izin verir. | D-006, D-030 |
| 4 | **Cihaz bilgisi koda gömülmez.** Register haritaları YAML profillerde; yeni marka = yeni profil. | Çok marka desteğinde çekirdek koda dokunmamak. | D-008, D-024, D-073 |
| 5 | **İçeride SI birimleri ve UTC.** Ölçek ve word order profilde çözülür; arayüz Europe/Istanbul gösterir. | Tek tip veri, markadan bağımsız analitik. | D-024, D-025 |
| 6 | **Yazma yalnızca komut tablosundan.** Her yazma onay kuralından ve audit'ten geçer, sonra geri okunarak doğrulanır. | İzlenebilirlik ve yanlış yazmaya karşı koruma. | D-012, D-048 |
| 7 | **Güvenli varsayılan.** Dinamik kısıtlama + keepalive: yazılım durursa inverter zaman aşımında %100'e döner. | Yazılım hatası ya da iletişim kopması santrali kısıtlı bırakmaz. | D-007, D-050 |
| 8 | **Önce simülatör.** Geliştirme ve testlerin tamamı simülatörde; gerçek cihaz yalnız Faz 10'da, kullanıcı onayıyla. | Sahaya zarar verme riskini sıfıra indirmek. | D-010, D-026 |
| 9 | **Her kayıtta `org_id`.** Başka bir org'un kaynağı "yok" (404) döner. | Çok kiracılı ürün. | D-011, D-037, D-080 |
| 10 | **Saf çekirdek, enjekte saat.** Alarm, plan, fiyat ve lisans kararları saf fonksiyonlar. | Test edilebilirlik; hızlandırılmış sim kapıları. | D-055, D-060, D-065 |
| 11 | **Hazır platform üzerine kurulmaz.** Grafana, ThingsBoard, Node-RED kullanılmıyor. | Ürünün farkı arayüzde ve kontrol güvenliğinde. | D-017 |

## 4. Bileşenler

| Bileşen | Paket | Görevi | Önemli kararlar |
| --- | --- | --- | --- |
| Sürücü katmanı | `sunowl/drivers` | Modbus transport (pymodbus), profil yükleme, codec, SunSpec keşfi | D-024, D-030, D-072 |
| Collector | `sunowl/collector`, `db/writer.py` | Gateway worker'ları, okuma planlayıcı, sağlık, ölçüm yazıcı (tampon + spool) | D-031, D-034, D-035, D-086 |
| Kontrol | `sunowl/control` | Komut servisi (yaşam döngüsü), runner, executor (yaz + geri oku), keepalive | D-048–D-054, D-079 |
| Alarm / bildirim | `sunowl/alarms`, `db/notify.py` | Kural motoru, alarm deposu, outbox → `sunowl notify` | D-055, D-057, D-058 |
| Kısıtlama otomasyonu | `sunowl/curtail`, `sunowl/prices` | Zaman/fiyat kuralları, scheduler, kuru çalıştırma, fiyat sağlayıcı | D-059–D-065 |
| Analitik / rapor | `sunowl/analytics`, `sunowl/reports` | Enerji, PR, performans, string; HTML/PDF/XLSX raporlar | D-066–D-071, D-078 |
| API | `sunowl/api` | REST, WebSocket, kimlik (JWT + TOTP), org, lisans, sistem, `/metrics` | D-037–D-040, D-081, D-084 |
| Web | `apps/web` | React 19 + Vite + TanStack + Tailwind + ECharts; PWA | D-041–D-047, D-052 |
| Simülatör | `sunowl/sim` | Kendi asyncio Modbus sunucusu, fizik modeli, hata enjeksiyonu | D-026–D-028 |
| Platform | `sunowl/db`, `sunowl/core` | Şema/göçler, sync, org'lar, yedek, nabız, lisans, loglama | D-033, D-080–D-086 |

## 5. Veri modeli (özet)

- **Hiyerarşi:** org → saha → gateway → cihaz (inverter / sayaç / hava sensörü). Config YAML'dan
  `config sync` ile yüklenir; kayıtlar silinmez, pasifleştirilir (D-033, D-077).
- **Ölçümler:** Geniş tablo (`measurements`), PK `(ts, device_id)`. Sabit kolonlar yanında `extra` JSONB;
  TimescaleDB varsa hypertable + cagg (D-032).
- **Anlık durum:** `device_status` (online/offline, son değerler) — tek kaynak sağlık izleme (D-035).
- **Kontrol:** `commands` (durum makinesi), `active_curtailments` (cihaz başına tek satır), `audit_log` (yalnız
  ekleme, tetikleyiciyle korunur) (D-048, D-050, D-053).
- **Türetilmiş veri:** `energy_daily`, `site_daily` (PR, ihracat), rapor ve bildirim outbox tabloları.
- **Platform:** `orgs` (sınırlar, 2FA zorunluluğu), `users`, `service_heartbeats`, `license`.

## 6. Kontrol güvenliği (komut yaşam döngüsü)

```
requested ──(onay kuralı)──▶ approved ──▶ queued ──▶ sent ──(geri okuma)──▶ verified | partial | failed
     └─▶ rejected / cancelled / expired (sent'ten önce)
```

- **Rol ve onay:** Komut için en az operator rolü gerekir. Onay kuralı org politikasına göre belirlenir (ör. dört
  göz). API yalnızca komut tablosuna yazar (D-051).
- **Yürütme:** Runner komutu `FOR UPDATE SKIP LOCKED` ile alır. Yazma, worker kuyruğuna öncelikli girer; aynı
  cihaza giden komutlar sırayla, farklı cihazlara gidenler paralel çalışır (D-049, D-054).
- **Doğrulama:** Her yazmadan sonra değer geri okunur. Sonuç komut kaydına ve audit'e yazılır (D-012).
- **Keepalive:** Dinamik sınır zaman aşımının yarısında yeniden yazılır. Süreç durursa inverter kendiliğinden
  %100'e döner (D-007, D-050).
- **Marka farkları:** Kendi zaman aşımı olmayan markalarda (Huawei, Sungrow, Solis, Growatt) güvenli mod inverter
  üzerinde ayarlanmalı. GoodWe yalnız izlenir (D-074–D-076, D-108, D-109).
- **Lisans salt okuma modu:** Sınırı kaldıran komutlar (reset, %100) her zaman serbest kalır (D-085).

## 7. Güvenlik

- **Kimlik:** argon2 ile şifre; HS256 JWT (erişim jetonu 15 dk, yenileme 7 gün) httpOnly çerezde (D-037).
- **2FA:** TOTP + yedek kodlar; org bazında zorunlu kılınabilir; 5 hatalı denemede kilit (D-081).
- **Giriş:** şifre denemesi hesap+IP başına sınırlı (sayaç API sürecinin belleğinde, tek API süreci varsayılır); çıkış ve
  şifre değişimi sunucuda oturumu kapatır; örnek/kısa JWT anahtarıyla API dışarıya açılmaz (D-102).
- **Kiracı izolasyonu:**
  - Her sorgu org filtreli.
  - OpenAPI'den türetilen test, bütün uç noktaları ve WebSocket'i başka org verisiyle dener (D-080).
- **Gizli bilgiler:**
  - `deploy/.env` yalnız kurulumda üretilir, izni 600.
  - Gateway IP'leri yalnız `data/` altında; repoya girmez.
  - Audit kaydı değiştirilemez (D-053, D-082).
- **Lisans:** Çevrimdışı Ed25519 doğrulaması; sunucu yalnız pakete gömülü genel anahtara güvenir (D-085).
- **Ağ:**
  - Caddy otomatik TLS ve güvenlik başlıkları sağlar.
  - `/metrics` uç noktası Bearer token ister (D-082, D-084).
  - Edge sahalar WireGuard tüneliyle bağlanır (D-086).

## 8. Dağıtım ve işletme

- **Docker Compose (tek sunucu):**
  - Servisler: `db`, `migrate` (tek seferlik), `api`, `collector`, `schedule`, `rollup`, `notify`, `reports`,
    `prices`, `backup`, `web` (Caddy).
  - İmajlar: tek Python imajı + web imajı (D-082). İmajda yalnız çalışma bağımlılıkları var; `scripts/install_test.py`
    gerçek kurulumu dener ve çöken servisi yakalar (CI'da `install` iş akışı, D-105).
- **Kurulum:** `scripts/install.sh` (sihirbaz, idempotent).
- **Yükseltme:** `scripts/upgrade.sh` (önce yedek alır).
- **Felaket kurtarma:** `scripts/restore.sh` — yedek önce geçici veritabanında doğrulanır, sonra yeniden adlandırma
  ile takas edilir; eski veritabanı saklanır.
- **Yedekleme:** Her gece pg_dump + manifest. Her yedek geçici bir veritabanına açılıp tablo sayımları
  karşılaştırılır. Saklama: son 7 gün + 4 hafta (D-083).
- **Gözlem:**
  - Süreç nabızları; Prometheus `/metrics`; `/system/health` ekranı.
  - JSON loglar (D-084).
- **Edge:** Collector saha PC'sinde çalışır. Bağlantı kesilince okumalar ~10 sn'de bir diske yazılır, bağlantı
  dönünce sırayla ve idempotent biçimde aktarılır (D-086).

## 9. Kalite özellikleri ve ölçümler

| Özellik | Nasıl sağlanıyor | Ölçüm |
| --- | --- | --- |
| Performans | Saha başına asyncio worker, toplu COPY | 10×35 sim: tur p95 4,64 sn (sınır 15 sn), 40,8 satır/sn |
| Veri bütünlüğü | Idempotent yazma, bellek + disk tamponu | Bench ve edge testlerinde kayıp 0 |
| Gecikme | LISTEN/NOTIFY, WebSocket delta | Canlı akış API payı p95 ≤ 2 sn |
| Kullanılabilirlik | Ayrı süreçler, nabız, yedek doğrulama | Felaket kurtarma 19,8 sn |
| Bakım kolaylığı | Profil YAML, saf çekirdek, pyright strict | 10 profil, testler 279 + 66 |
| Kurulabilirlik | Compose + sihirbaz | Temiz kurulum 54 sn |

Performans kabul süreci: `sunowl bench`, `evals/bench_baseline.json` temeline göre; tolerans %20 (D-021, D-036).

## 10. Değerlendirilip seçilmeyen yaklaşımlar

| Yaklaşım | Neden seçilmedi | Karar |
| --- | --- | --- |
| MQTT/NATS mesaj kuyruğu | Bu ölçekte gereksiz işletme yükü; LISTEN/NOTIFY yeterli | D-005 |
| Grafana / ThingsBoard / Node-RED | Ürün farkı ve kontrol güvenliği bizde olmalı | D-017 |
| uv workspace (çok paket) | Tek imaj ve tek paket daha basit | D-019 |
| Yerel mobil uygulama | Önce PWA | D-016 |
| Tüm saha için tek akran eşiği (performans) | DC/AC farkı sağlam inverterleri işaretledi; kendi taban çizgisine geçildi | D-067 → D-071 |
| Karışık markalı hatta broadcast | Farklı register haritaları yanlış yazma riski taşır | D-079 |
| Edge için çift yönlü çoğaltma veya ayrı ajan | Fazla kod ve işletme yükü; mevcut toplayıcı yeterli | D-086 |
| nginx (web) | Caddy otomatik TLS sağlıyor | D-082 |

## 11. Bilinen sınırlar ve riskler

- **Sahada doğrulanmamış:** Hiçbir profil sahada doğrulanmadı. ABB, Entes, IMT, Huawei, Sungrow, Solis, Growatt ve GoodWe üretici belgesiyle;
  diğerleri resmî belgeyle karşılaştırılmadı (vendors/ihtiyac-listesi.md). Faz 10 pilotunda cihaz başına doğrulama listesi uygulanacak.
- **Edge:** Bağlantı kesildiğinde kontrol yok (bilinçli, D-007). Çok kiracılı edge için ingest API gerekiyor.
- **Lisans:**
  - Satıcı anahtarı pakette değil, yani denetim kapalı.
  - Lisans kurulumun tamamını kapsıyor; birden çok müşteri aynı sunucudaysa org yöneticisi toplam MWp'yi görür.
- **Ertelenenler:** gerçek bildirim kanalları (SMTP, Telegram hesabı).
- **Ölçek:** Tek sunucu varsayımı. Birkaç bin cihazın üzerine çıkıldığında TimescaleDB zorunlu hâle gelir; yatay
  ölçek ayrıca tasarlanmalı.
