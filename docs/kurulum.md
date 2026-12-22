# SunOwl kurulumu (tek sunucu, Docker Compose)

Hedef: temiz bir Linux sunucuda tek komutla çalışan SunOwl. Karar: D-082.

## Gereksinimler
- Linux (x86_64 veya arm64), 2 vCPU, 4 GB RAM, 40 GB disk (10 saha × 35 inverter için; 1 yıl ham veri ≈ 15 GB).
- Docker Engine 24+ ve Compose v2 eklentisi (`docker compose version`).
- Gateway'lere (Modbus TCP) sunucudan erişim: LAN veya VPN (D-003).
- Public alan adı varsa 80/443 portları dışarı açık (Let's Encrypt); yoksa yerel sertifika kullanılır.

## İlk kurulum
```bash
git clone <depo> sunowl && cd sunowl
bash scripts/install.sh
```
Sihirbaz sırasıyla:
1. Docker'ı denetler.
2. `deploy/.env` dosyasını rastgele DB şifresi ve JWT anahtarıyla oluşturur (izin 600). Sorular: alan adı/IP, TLS modu, kuruluş kimliği, portlar.
3. `data/fleet.yaml` yoksa örnekten oluşturur ve durur: sahaları, gateway IP'lerini ve cihazları girip betiği yeniden çalıştırın. `data/` repoya girmez.
4. İmajları derler, veritabanını başlatır, şemayı yükseltir (`migrate` servisi).
5. Kuruluşu ve ilk yöneticiyi oluşturur. Şifre verilmezse geçici şifre bir kez ekrana yazılır. İlk girişten sonra **Ayarlar → Hesap güvenliği**'nden 2FA'yı açın.
6. `fleet.yaml`'ı veritabanına eşitler, tüm servisleri başlatır ve `https://<alan>/api/health`'i bekler.

Etkileşimsiz kullanım: `--yes --domain scada.firma.com --tls ops@firma.com --org firma --admin-email ops@firma.com`.
Deneme için `--demo`: simülatör filosu (2 saha × 5 inverter), gerçek cihaza bağlanmaz.

## TLS
| `SUNOWL_TLS_MODE` | Ne olur |
| --- | --- |
| `internal` | Caddy'nin yerel CA'sı (LAN, IP, localhost). Tarayıcı ilk girişte uyarır. |
| e-posta adresi | Let's Encrypt; alan adının DNS'i sunucuyu göstermeli, 80/443 açık olmalı. |

## Servisler
| Servis | Görev |
| --- | --- |
| db | PostgreSQL 16 (`pgdata` hacmi) |
| migrate | Tek seferlik şema yükseltme; CLI görevleri için de: `docker compose --project-directory deploy run --rm migrate <komut>` |
| api | FastAPI (yalnız iç ağda; dışarıya web üzerinden) |
| web | Caddy: arayüz, `/api` ve `/api/ws` yönlendirme, TLS, güvenlik başlıkları |
| collector | Gateway okuma + komut yürütme (gateway başına tek bağlantı) |
| schedule, rollup, notify, reports | Otomatik kısıtlama, günlük enerji özeti, bildirimler, e-posta raporları |
| backup | Her gece (`SUNOWL_BACKUP_AT`, yerel saat) yedek + geçici veritabanında geri yükleme denetimi + saklama (7 gün, 4 hafta) |
| sim | Yalnız `--profile sim` (demo ve kurulum testi) |

Bildirim/rapor için Telegram ve SMTP bilgileri `deploy/.env`'e eklenir (örnek: `deploy/.env.example`), ardından `docker compose --project-directory deploy up -d`.
Kime ne gideceği **Web → Bildirimler** sayfasında (yönetici) ayarlanır; orada bir kez kaydedildikten sonra `fleet.yaml`'daki `notify` bölümü yok sayılır (D-103).

## Günlük işler
```bash
docker compose --project-directory deploy ps
```
```bash
docker compose --project-directory deploy logs -f --tail 100 collector
```
```bash
docker compose --project-directory deploy run --rm migrate config sync --config /data/fleet.yaml
```
`fleet.yaml` değişince son komutla eşitleyin ve `collector`'ü yeniden başlatın (`... restart collector`).

Şifresini unutan kullanıcıya yönetici geçici şifre verir. Tek yönetici giremiyorsa sunucuda:
```bash
docker compose --project-directory deploy run --rm migrate user reset-password --email yonetici@firma.com
```
Geçici şifreyle ilk girişte yeni şifre istenir; kullanıcının açık oturumları kapanır.
Aynı adresten bir hesaba 5 hatalı şifre denemesinden sonra 15 dakika beklenir.

Elle (betiksiz) kurulumda `SUNOWL_JWT_SECRET` zorunludur (en az 32 karakter); yoksa ya da örnek değerdeyse API açılmaz:
```bash
openssl rand -hex 48
```

Kuruluş ve sınırlar (platform işletmecisi, D-080):
```bash
docker compose --project-directory deploy run --rm migrate org list
```

## Yedekleme
`backup` servisi her gece `backups/sunowl-YYYYmmdd-HHMMSS.dump` ve yanında `.json` manifest yazar. Manifestte sha256, şema sürümü ve dökümle aynı anlık görüntüden alınmış tablo satır sayıları vardır. Ardından yedeği geçici bir veritabanına açar ve sayımları karşılaştırır; sonuç `backups/last_verify.json` dosyasına yazılır. `backups/` klasörünü sunucu dışına da kopyalayın (ör. rsync/rclone; kapsam dışı).

Elle yedek almak ve en son yedeği doğrulamak için:
```bash
docker compose --project-directory deploy run --rm migrate backup run
```
```bash
docker compose --project-directory deploy run --rm migrate backup verify
```
Felaket kurtarma (canlı veritabanını bir yedekle değiştirir; mevcut veritabanı `sunowl_before_<zaman>` adıyla
saklanır, servisler durdurulup yeniden başlatılır):
```bash
scripts/restore.sh backups/sunowl-YYYYmmdd-HHMMSS.dump
```
Yedek önce geçici bir veritabanına açılıp manifestle karşılaştırılır; uyuşmazsa canlı veritabanına dokunulmaz.

Loglar JSON satırıdır (`SUNOWL_LOG_FORMAT=json`): `docker compose --project-directory deploy logs collector | jq .`

## Gözlem
- **Web → Sistem** (yalnız yönetici) şunları gösterir:
  - servislerin son nabzı (her süreç 30 sn'de bir yazar, 3 kez kaçırırsa "yanıt vermiyor");
  - gateway bağlantısı ve gecikmesi;
  - cihaz durumu;
  - son yedek ve geri yükleme denetiminin sonucu.
- **Prometheus:** `https://<alan>/api/metrics` adresine `Authorization: Bearer $SUNOWL_METRICS_TOKEN` başlığıyla istek atın (`deploy/.env`; kurulum üretir, boşsa uç kapalıdır). Başlıca metrikler:
  - `sunowl_service_up`, `sunowl_gateway_connected`, `sunowl_devices`;
  - `sunowl_backup_age_seconds`, `sunowl_backup_verify_ok`;
  - `sunowl_http_requests_total`, `sunowl_http_request_duration_seconds_bucket`.

## Lisans

Lisans, kurulu güç (MWp, DC) ve son geçerlilik gününü taşıyan imzalı bir metindir; sunucuda internet gerekmeden doğrulanır.

```bash
docker compose --project-directory deploy run --rm -T migrate license install - < lisans.txt
docker compose --project-directory deploy run --rm -T migrate license status
```

- Lisans yoksa, süresi dolmuşsa veya kurulu güç lisansı aşıyorsa 14 gün boyunca uyarı bandı gösterilir.
- Sonra **salt okuma**: izleme, alarm ve raporlar sürer; kontrol komutları (sınır kaldırma hariç), otomatik
  kısıtlama, kural/fiyat değişikliği ve güç artıran saha ekleme kapanır. Yeni lisans kurulunca hemen açılır.
- Satıcı tarafı (yalnız satıcı): `sunowl license keygen --out <repo dışı dosya>` (genel anahtar satırı
  `sunowl/core/license_keys.txt`'e eklenir), `sunowl license issue --key ... --licensee ... --max-mwp ... --expires YYYY-AA-GG`.

## Edge (saha PC'si)

İnterneti zayıf sahalar için toplayıcı sahada çalışabilir: bkz. [edge.md](edge.md).

## Yükseltme
```bash
git pull && bash scripts/upgrade.sh
```
Sırası: `pg_dump` yedeği (`backups/`), yeni imajlar, şema yükseltme, servislerin yeniden başlatılması, `/api/version` denetimi. Şema yükseltmesi başarısız olursa eski servisler çalışmaya devam eder.

Yedekten dönüş:
```bash
docker compose --project-directory deploy exec -T db pg_restore -U sunowl -d sunowl --clean < backups/<dosya>.dump
```

## Kurulum testi (geliştirici)
`uv run python scripts/install_test.py --json evals/install_test.json` repodaki dosyaların temiz bir kopyasını `--demo` ile kurar. Ardından HTTPS üzerinden şunları denetler:
- giriş ve güvenli çerez;
- sahalar, tüm cihazların çevrimiçi olması ve WebSocket;
- SPA yönlendirmesi.

Sonra `upgrade.sh` ve tekrar `install.sh` (idempotent) çalıştırılır ve her şey silinir. Bir kaç dakika sürer.
