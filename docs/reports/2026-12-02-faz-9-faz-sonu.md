# SunOwl ilerleme raporu — 2026-12-02 — Faz 9 faz sonu

## Özet
Faz 9 kapısı geçti. Temiz sunucuya kurulum 54 sn sürüyor, kapı sınırı 30 dk. Yedekten felaket kurtarma uçtan uca
doğrulandı: yedekten sonra yapılan değişiklik geri alındı, servisler yeniden ayağa kalktı. Org izolasyonu bütün
API uç noktalarında test ediliyor. Lisans uygulaması imzalı, ek süreli ve salt okumaya geçiyor; ancak satıcının
genel anahtarı henüz pakette olmadığı için denetim şu an kapalı. Edge kararı verildi: mevcut toplayıcı + WireGuard.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 04-lisans | f93921f | Ed25519 imzalı lisans (MWp + süre), 14 gün ek süre → salt okuma, CLI/API/web bandı |
| 05-edge-secenegi | 978e394 | Kesintide periyodik spool, SIGTERM'de kayıpsız kapanış, değerlendirme docs/edge.md |
| 06-faz9-kapisi | (bu commit) | `backup restore` + scripts/restore.sh, kurulum testine felaket kurtarma |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Test sayısı / durum | Python 279 (slow 4 dahil), web 66, yeşil | 261 / 61 | yeşil |
| Temiz kurulum (derleme dahil) | 54 sn | 40 sn | ≤ 30 dk |
| Yükseltme (yedekli) / yedek doğrulama | 5,7 sn / 2,9 sn | 5,5 / 3,1 | — |
| Felaket kurtarma (durdur, geri yükle, başlat) | 19,8 sn; yedek sonrası değişiklik geri alındı | — | çalışır |
| Geri yüklemeden sonra HTTPS / cihaz | 200, 10/10 çevrimiçi, WS tamam | — | tamamı |
| İki org izolasyonu | OpenAPI tabanlı test: tüm uç noktalar + WS | — | sızıntı yok |
| Lisans | imza/sahtecilik, ek süre, salt okuma, sınır kaldırma serbest | — | test yeşil |
| Edge: DB kesintisi + SIGTERM | çevrimdışı okumaların tamamı merkeze ulaştı | — | kayıpsız |

## Yeni kararlar
- D-085: Lisans: MWp + son gün, Ed25519, 14 gün ek süre → salt okuma (izleme sürer, sınır kaldırma serbest).
- D-086: Edge: mevcut collector sahada + WireGuard; kesintide disk spool; ingest API ertelendi.

## Riskler ve açık konular
- `license_keys.txt` boş: satıştan önce satıcı `sunowl license keygen` çalıştırmalı, genel anahtarı commit etmeli.
- Lisans kurulumun bütün org'larını kapsar. Çok kiracılı barındırmada org yöneticisi platformun toplam MWp'sini görür.
- Edge'in çok kiracılı kullanımı için ingest API + cihaz token'ı gerekiyor. Kesinti sırasında kontrol yok
  (bilinçli: D-007, inverter %100'e döner).
- Geri yükleme eski veritabanını `sunowl_before_*` adıyla saklar. Disk dolmasın diye elle silinmeli.
- Ertelenen: EPİAŞ PTF (hesap gerekiyor), gerçek Telegram/SMTP.

## Sıradaki
- Faz 10 — Pilot (gerçek sahalar): 01-salt-okuma-ges01.
- Kullanıcıdan beklenen: Faz 10 gerçek cihaza bağlanır. Her okuma ve yazma adımı için o oturumda açık onay,
  gerçek gateway IP'leri (yalnız data/ altında) ve saha erişimi gerekiyor.
