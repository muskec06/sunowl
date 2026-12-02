# Edge seçeneği — değerlendirme (Faz 9/05, D-086)

**Soru:** İnterneti zayıf sahada toplayıcı sahadaki mini PC'de çalışsın, merkezle tamponlu senkron olsun mu; nasıl?

## Seçenekler

| | A) Mevcut toplayıcı sahada, merkez PostgreSQL'e WireGuard üzerinden | B) Sahada tam SunOwl + çoğaltma | C) Edge ajanı + HTTPS ingest API |
|---|---|---|---|
| Yeni kod | Az (bu adım) | Çok (çift yönlü çoğaltma, çakışma) | Orta-çok (ingest/komut API, token, kuyruk) |
| Kesintide veri | Diskte tampon, dönüşte sıralı ve idempotent tekrar | Yerel DB | Yerel kuyruk |
| Kesintide kontrol | Komut gelmez; keepalive durur → inverter timeout sonunda %100 (D-007, güvenli) | Yerel kontrol sürer | Komut gelmez (A ile aynı) |
| Güvenlik | Edge'de merkez DB kullanıcısı: tek müşterili kurulumda kabul, çok kiracılıda risk | Aynı | En iyi (cihaz başına token, yalnız yazma) |
| İşletme | WireGuard + `collect` konteyneri | İki veritabanı işletmek | Ek servis |

## Karar

**A** seçildi. Toplayıcı zaten kayıpsız tamponlu (bellek → disk spool → `ON CONFLICT DO NOTHING` ile tekrar oynatma).
Bu adımda edge için eksikler kapatıldı:

- Kesinti sürerken tampon ~10 sn'de bir diske yazılır: elektrik kesintisi/çökmede en fazla saniyeler kaybolur.
- `docker stop` (SIGTERM) düzgün kapanış: bellek tamponu diske yazılır (merkezi kurulumda da geçerli bir düzeltme).
- DB yokken runner/keepalive/alarm döngüleri tek satır uyarı yazar (saatlerce traceback yok).
- Yazıcı bağlantısında 60 sn komut zaman aşımı (yarı kopuk hatlarda takılmaz).

Kabul testi (`tests/test_edge.py`): simülatör + gerçek `sunowl collect` süreci, merkez DB erişilemez, SIGTERM,
DB erişilebilir hâlde yeniden başlatma → çevrimdışı alınan tüm okumalar merkeze ulaşır.

## Kurulum (saha PC'si)

1. Saha PC'si (x86-64 veya ARM64, 2 GB RAM, SSD) + WireGuard tüneli merkeze; PostgreSQL yalnız tünel arayüzünde dinler.
2. `deploy/.env` yalnızca `SUNOWL_DATABASE_URL` (tünel IP'si) içerir; `docker compose up -d collector`.
3. `data/spool` kalıcı birim olmalı; 35 inverter × 5 sn ≈ 7 satır/sn ≈ günde ~60 MB JSON, bir haftalık kesinti rahat sığar.

## Bilinen sınırlar (sonraya)

- Kesinti sırasında kontrol yok; keepalive bırakır, inverterler %100'e döner (bilinçli güvenli varsayılan).
- Alarm durumu başlangıçta DB yoksa geri yüklenmez; DB dönünce yeniden değerlendirilir.
- Çok kiracılı barındırmada edge için C (ingest API + cihaz token'ı) gerekir; ilk müşteri gelene kadar ertelendi.
