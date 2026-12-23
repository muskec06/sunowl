# SunOwl — Özellik ve durum matrisi

Güncelleme: 2026-12-23 (ek/17; Faz 10 pilot bekliyor). Kaynaklar: docs/history/faz-*.md, DECISIONS.md,
faz raporları, `sunowl bench`.

**Önemli:** Aşağıdaki "hazır" işaretli özelliklerin tamamı simülatörde ve testlerde doğrulandı. Gerçek sahada
henüz hiçbiri denenmedi. Gerçek cihaz ilk kez Faz 10'da kullanılacak.

İşaretler:
- ✅ hazır: kod var, test ve faz kapısı geçti (simülatörde).
- 🟡 kısmi: çalışıyor, ama eksik ya da sınırlı bir tarafı var.
- ⏳ ertelendi: bir dış bağımlılık veya karar bekliyor.
- ❌ yok: kapsam dışı ya da planlanmadı.
- 🔬 saha: sahada ayrıca doğrulanması gerekiyor (Faz 10).

## 1. Modül matrisi

| Modül | Özellik | Durum | Kanıt / test | Not |
| --- | --- | --- | --- | --- |
| **Haberleşme** | Gateway başına tek bağlantı + tek kuyruk, komut önceliği | ✅ 🔬 | faz-1 kapısı, bench | D-006, D-030 |
| | Okuma planlayıcı (fast 10 sn / slow 60 sn / static 1 sa) | ✅ | test_poller | D-031 |
| | Haberleşme sağlığı (gateway p95, hata oranı, online/offline) | ✅ | test_health | D-035 |
| | Kopma/yeniden bağlanma, geri çekilme | ✅ 🔬 | sim hata enjeksiyonu | Gerçek gateway davranışı bilinmiyor |
| **Veri** | Ölçüm yazıcı (COPY, idempotent, kayıpsız tampon + disk spool) | ✅ | test_writer, test_edge | D-034, D-086 |
| | TimescaleDB (hypertable, cagg, sıkıştırma) | 🟡 | göç 0002 | İsteğe bağlı; düz PostgreSQL ile de çalışır (D-018) |
| | Rollup / enerji (sayaç farkı, aykırı değer ayıklama) | ✅ | test_energy | D-066 |
| **API** | REST okuma uçları, otomatik zaman kovası | ✅ | faz-2 kapısı | D-038 |
| | Canlı akış (WebSocket, delta, p95 ≤ 2 sn) | ✅ | faz-2 kapısı | D-039, D-040 |
| | Kimlik: argon2, JWT çerezi, roller viewer/operator/admin | ✅ | test_auth | D-037 |
| | 2FA (TOTP + yedek kod, org zorunluluğu) | ✅ | test_2fa | D-081 |
| | Giriş güvenliği: deneme sınırı, şifre değiştirme/sıfırlama, geçici şifre, gerçek çıkış, güvenli anahtar zorunluluğu | ✅ | install_test | D-102 |
| **Web** | Genel bakış, saha, inverter, grafik ekranları | ✅ | faz-3 kapısı (Playwright + Lighthouse) | D-043…D-047 |
| | Saha listesi sayfası (`/sites`) | ✅ | vitest | ek/09 |
| | Yönetim ekranları: kullanıcılar, bildirim kuralları, tatil günleri | ✅ | vitest, test_notify_rules, test_holidays | ek/13–ek/15, D-103 |
| | Kontrol, audit, alarm, plan, analitik, ayarlar, sistem ekranları | ✅ | vitest | |
| | Türkçe/İngilizce (dil seçici, anahtar eşitliği testi), koyu/açık tema | ✅ | i18n.test | D-042, D-087 |
| | Marka: SunOwl logosu, favicon, PWA manifest + ikonlar | ✅ | faz-3 kapısı (Lighthouse mobil 87) | D-087 |
| | PWA çevrimdışı önbellek (service worker), push bildirimi | ❌ | — | Manifest var; service worker yok (D-016) |
| | Yerel mobil uygulama | ❌ | — | Önce PWA (D-016) |
| **Kontrol** | Komut yaşam döngüsü, onay kuralları, audit | ✅ | faz-4 kapısı | D-048, D-051 |
| | Yürütücü: yazma + geri okuma ile doğrulama | ✅ 🔬 | test_executor | D-012, D-049 |
| | Dinamik kısıtlama + keepalive (yazılım durursa %100) | ✅ 🔬 | test_keepalive | D-007, D-050 |
| | Broadcast yazma (tek marka hatlarda) | ✅ 🔬 | test_executor | D-079 |
| | Audit log (yalnız ekleme, DB tetikleyicisi) | ✅ | test_audit | D-053 |
| | Yazma kilidi (saha/gateway `writes`, varsayılan kapalı, sürücü katmanında red) | ✅ | test_write_lock | D-090 |
| **Alarm** | Alarm motoru (profil kodu, arıza durumu, düşük performans, string) | ✅ | faz-5, faz-7 kapıları | D-055, D-058, D-068 |
| | Alarm merkezi (onay, filtre) | ✅ | | |
| | Bakım modu + alarm susturma (süreli, kapsam saha/gateway/cihaz, bitiş özeti, planlı duruş) | ✅ | test_maintenance | D-091 |
| | Bildirim outbox (e-posta, Telegram), eskalasyon, ekrandan kural düzenleme | 🟡 ⏳ | test_notify | Kod hazır; gerçek SMTP/Telegram hesabı ertelendi |
| **Kısıtlama otomasyonu** | Zaman planı kuralları | ✅ | test_schedule | D-060 |
| | Fiyat kuralları (PTF kademeleri, histerezis) | ✅ | test_price_rules | D-061 |
| | Scheduler (otomatik komut, kiralama) | ✅ 🔬 | faz-6 kapısı | D-062, D-065 |
| | Plan ekranı + kuru çalıştırma (gelir etkisi) | ✅ | | D-063, D-064 |
| | Elle fiyat girişi | ✅ | | D-013 |
| | EPİAŞ PTF otomatik çekme (Şeffaflık 2.0, TGT önbelleği, `prices` servisi) | ✅ | test_epias | D-088; gerçek hesapla denendi (ek/06) |
| **Analitik** | Enerji, performans, PR, akran karşılaştırma | ✅ | faz-7 kapısı | D-066, D-071, D-078 |
| | PR sütunu: saha ve filo, raporla aynı hesap | ✅ | test_site_pr | D-104; ışınım sensörü ister |
| | String ızgarası | ✅ | | D-068 |
| | Raporlar (HTML/PDF/XLSX), e-posta ile gönderim | ✅ 🟡 | test_reports | Gönderim SMTP hesabına bağlı |
| **Çok marka** | Profil sistemi (YAML), SunSpec otomatik keşif | ✅ | faz-8 kapısı | D-008, D-072, D-073 |
| | Sayaç ve ışınım sensörü, saha ihracatı | ✅ | | D-077, D-078 |
| **Ürünleşme** | Çok kiracılı yapı (org sınırları, askıya alma, izolasyon) | ✅ | test_tenancy (bütün uç noktalar) | D-080 |
| | Kurulum paketi (Docker Compose, Caddy TLS, sihirbaz) | ✅ | install_test: 72 sn, bütün servisler ayakta | D-082, D-105 |
| | Yedekleme + gece doğrulama + felaket kurtarma | ✅ | test_backup, install_test | D-083 |
| | Gözlem: nabız, Prometheus `/metrics`, sistem ekranı | ✅ | test_system | D-084 |
| | Lisans (MWp + süre, ek süre → salt okuma) | 🟡 | test_license | Satıcı anahtarı pakette yok, yani denetim kapalı (D-085) |
| | Edge (saha PC'si, WireGuard, disk tampon) | 🟡 | test_edge | Çok kiracılı edge için ingest API ertelendi (D-086) |
| **Simülatör** | Modbus sim (fizik, hata enjeksiyonu, çok marka) | ✅ | | D-026…D-028 |

## 2. Cihaz / marka matrisi

| Profil | Tür | Okuma | Kısıtlama | Aç/kapa | Doğrulama |
| --- | --- | --- | --- | --- | --- |
| ABB TRIO-20/27.6 (`abb_trio_gt05`) | inverter | ✅ | dinamik + kalıcı | ✅ | 🔬 Pilotta PDF ile (D-025) |
| Huawei SUN2000 | inverter | ✅ | dinamik (periyodik yeniden yazma) | — | 🔬 Resmî belgeyle karşılaştırıldı (ek/19); güvenli mod sahada ayarlanmalı (D-074) |
| Sungrow SG CX / CX-P2 | inverter | ✅ | dinamik | ✅ | 🔬 Resmî belgeyle karşılaştırıldı (ek/19, D-075) |
| Solis 3P (50 kW+) | inverter | ✅ | dinamik | ✅ | 🔬 Resmî belgeyle karşılaştırıldı (ek/20, D-108) |
| Growatt MAX | inverter | ✅ | dinamik + kalıcı | ✅ | 🔬 Resmî belgeyle karşılaştırıldı (ek/20, D-108) |
| GoodWe DT | inverter | ✅ | ❌ yalnız izleme | ❌ | 🔬 G3 belgesiyle karşılaştırıldı (ek/21, D-109) |
| SunSpec (genel) | inverter | ✅ keşif | dinamik (model 123) | — | 🔬 (D-072) |
| Janitza UMG 604-PRO / 96RM | sayaç | ✅ | — | — | 🔬 Resmî belgeyle karşılaştırıldı (ek/22, D-110) |
| Entes MPR-3xS/4xS, MPR-60S/63 | sayaç | ✅ | — | — | 🔬 Resmî tabloyla yazıldı (ek/18) |
| Işınım sensörü (IMT Si-RS485) | hava | ✅ | — | — | 🔬 Resmî belgeyle yazıldı (ek/18) |

ABB dışındaki markalar için gereken belge ve bilgiler: [vendors/ihtiyac-listesi.md](vendors/ihtiyac-listesi.md).

## 3. Kalite göstergeleri (son ölçüm)

| Gösterge | Değer | Sınır / hedef |
| --- | --- | --- |
| Testler | Python 356 (+4 yavaş), web 102; ruff ve pyright temiz | yeşil |
| Bir sahada 35 inverterin tam okuma süresi, p95 (10×35 sim, 40 ms hat gecikmesi) | 4,64 sn | ≤ 15 sn |
| Veri kaybı / hata oranı (bench) | 0 / %0 | 0 |
| Canlı akış gecikmesi (API payı) | p95 ≤ 2 sn | ≤ 2 sn |
| Saha geneli dinamik komut (24 cihaz) | 37 sn | ≤ 90 sn |
| Temiz kurulum / felaket kurtarma | 72 sn / 31 sn | ≤ 30 dk / çalışır |

## 4. Yapılacaklar (TODO)

| Öncelik | İş | Engel / sahibi |
| --- | --- | --- |
| P0 | Faz 10/01: GES01'den salt okuma | Kullanıcı onayı + gateway IP'si (data/) |
| P0 | ABB register ve durum tablolarını sahada doğrulama | Faz 10 |
| P0 | Gerçek RS-485 tur süresi ve zaman aşımı ayarı | Faz 10 |
| P1 | Faz 10/02–05: 10 sahayı izleme, ilk yazma, saha kısıtlaması, otomatik plan | Her adımda kullanıcı onayı |
| P1 | Satıcı lisans anahtarı (`sunowl license keygen`) ve genel anahtarın commit edilmesi | Satıcı (kullanıcı) |
| P1 | Gerçek SMTP / Telegram hesapları | Kullanıcı kararı (ertelendi) |
| ✅ | EPİAŞ hesabıyla canlı deneme (ek/06) | Tamam |
| ✅ | Yazma kilidi (ek/02) ve bakım modu/alarm susturma (ek/03) | Tamam |
| P1 | Reaktif izleme + ceza takibi (ek/04a), reaktif/cos φ kontrolü (ek/04b) | 04a1–04a2 tamam (oran + alarm + API + kart, grafik Q, rapor); ABB inverter Q 🔬 faz-10; 04b sahada onaylı doğrulama ister |
| ✅ | `/sites` saha listesi (ek/09), giriş güvenliği (ek/12), kullanıcı, bildirim ve tatil ekranları (ek/13–15) | Tamam |
| P2 | Telegram/e-posta bildirimlerinde kural bazında dil (TR/EN) | — |
| P2 | Çok kiracılı edge için ingest API + cihaz token'ı | İlk edge müşterisi |
| P2 | Org yöneticisinden platform toplam MWp'sini gizleme (çok kiracılı barındırma) | Ürün kararı |
| P2 | Geri yüklemeden sonra eski `sunowl_before_*` veritabanını temizleme hatırlatması | — |
| P3 | Diğer markaların sahada doğrulanması (Huawei, Sungrow, Solis, Growatt, GoodWe, Entes) | Üretici belgeleri (vendors/ihtiyac-listesi.md) + ilgili saha |

## 5. Pilot öncesi değerlendirme: yeterli mi, ne eksik? (2026-12-04)

> Güncelleme 2026-12-22: reaktif izleme ve kontrol (ek/04a, 04b) tamam, sahada doğrulama bekliyor; yazma kilidi, bakım modu
> ve eskalasyon tamam. Giriş denemesi sınırı ve şifre değiştirme/sıfırlama da eklendi (ek/12).

**Sonuç:** Pilot (10 saha × 35 ABB TRIO: izleme, alarm, elle ve otomatik kısıtlama) için yazılım **yeterli**. Pilotu
engelleyen yazılım eksiği yok. Asıl açıklar sahada çıkacak (register doğrulaması, RS-485 süreleri). Ürün olarak satmak
için ise aşağıdaki boşluklar var. En önemlileri reaktif güç ve bakım modu.

| Öncelik | Eksik | Neden önemli | Tahmini iş | Karar |
| --- | --- | --- | --- | --- |
| ✅ ek/02 | Gateway/saha **yazma kilidi** (`writes: false`, sürücü katmanında red) | Faz 10/01–02 boyunca gerçek cihaza yanlışlıkla yazmayı kodla imkânsız kılar; `--read-only` bayrağından güçlü | Küçük | — |
| ✅ ek/03 | **Bakım modu / alarm susturma** (saha, gateway, cihaz; süreli; audit'li) | Devreye alma ve bakımda Telegram/e-posta yağmuru olmaz; PR/kullanılabilirlik hesabı bozulmaz | Küçük–orta | — |
| Pilot 02 | Gerçek **Telegram/SMTP** hesabı | Alarm gelmeyen izleme sistemi pilotta işe yaramaz | Yapılandırma | Kullanıcı (ertelendi) |
| Ürün P1 | **Reaktif güç**: cos φ / Q izleme + **reaktif ceza takibi** (sayaçtan endüktif/kapasitif oran, EDAŞ sınırları) | Türkiye'de lisanssız GES'lerin sık yaşadığı maliyet; satışta güçlü argüman | Orta | Sınır değerleri müşteriyle doğrulanmalı |
| Ürün P1 | **Reaktif güç / cos φ kontrolü** (ABB 5xx reaktif register'ları, komut tablosu + geri okuma) | EDAŞ/TEİAŞ talebiyle güç faktörü ayarı | Orta | Faz 10 sonrası, sahada doğrulama ister |
| ✅ ek/05 | **Alarm eskalasyonu** (X dk onaylanmazsa üst kişiye) | 7/24 saha güvencesi; bekçi/operatör kaçırırsa yönetici haberdar olur | Küçük | — |
| Ürün P2 | **Üretim tahmini** (ertesi gün, hava tahmininden) + gerçekleşen karşılaştırma | Gelir planı, kısıtlama kararını önceden görmek; lisanslı santralde dengesizlik maliyeti | Orta | Hava tahmini servisi seçimi (ücretli olabilir) |
| Ürün P2 | **Arıza / iş emri kaydı** (alarmdan iş emri, not, fotoğraf, kapanış) | Bakım ekibinin tek yerden çalışması; O&M firmalarına satış | Orta | — |
| Ürün P2 | **Entegrasyon**: API anahtarı (servis hesabı), webhook, isteğe bağlı MQTT/Modbus TCP çıkışı | Müşterinin SCADA/ERP/BI sistemine veri verme | Orta | — |
| Ürün P2 | PWA service worker + push bildirimi | 10+ sahada gezinme; mobilde çevrimdışı görünüm | Küçük–orta | — |
| Ürün P3 | Ekipman envanteri (seri no, firmware, garanti bitişi; 1 sa statik okumadan) | Garanti takibi, değişen cihazın izi | Küçük | — |
| Ürün P3 | Telegram/e-posta dili (TR/EN), SSO (OIDC) | Kurumsal ve yabancı müşteri | Küçük / orta | SSO: müşteri isteğine göre |
| Ürün P3 | YEKDEM / dengesizlik gelir hesabı | Lisanslı santral müşterisi için | Orta | Ürün kararı |

**Öneri:** Faz 10/01'den önce iki küçük adım: (1) yazma kilidi, (2) bakım modu + alarm susturma. İkisi de
simülatörde test edilir, gerçek cihaza dokunmaz. Reaktif güç ve tahmin, pilotta ABB reaktif register'ları ve gerçek
sayaç verisi görüldükten sonra planlanmalı.

