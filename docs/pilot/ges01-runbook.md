# GES01 salt okuma — saha runbook'u (faz-10/01b)

Hiçbir adım yazma yapmaz: `writes: false` (D-090) + `--read-only` (komut yürütücü ve keepalive kapalı, tüm
gateway'ler çalışma anında yeniden kilitlenir) + sürücü katmanı yazmayı hatta çıkmadan reddeder.

## Ön koşullar (kullanıcı)
1. Gateway'e erişen sunucu (Docker Compose kurulu, `deploy/`), PostgreSQL çalışıyor.
2. GES01 gateway IP'si, portu, modeli ve inverter listesi (isim, slave ID, nominal kW).
3. Bu oturumda gerçek sahadan okumaya açık onay (CLAUDE.md "Saha güvenliği").

## Adımlar
1. `cp examples/fleet.pilot-ges01.example.yaml data/fleet.yaml` → IP ve 35 inverteri doldur (`writes: false` kalsın).
2. Sonda (birkaç dakika, DB'siz):
   `uv run sunowl probe --site GES01 --rounds 3 --out data/pilot/ges01-probe.md`
   - Çıkış kodu 0 = GEÇTİ. "word order" bulgusu → profilde `default_word_order` (şu an CDAB) yanlış olabilir;
     bütün inverterlerde aynı hata varsa profil, tek inverterde ise o cihaz/adres sorunlu.
   - "yanıt yok" → slave ID, RS-485 hattı veya gateway ayarı. "adres X, fleet.yaml'da Y" → listeyi düzelt.
   - Rapordaki p95 ve önerilen `fast_s`/`slow_s` ile `timeout_s` ve `polling` ayarlanır.
3. Toplayıcı (48 saat):
   `uv run sunowl collect --config data/fleet.yaml --read-only`
   Açılışta "read-only: komut yürütücü kapalı…" satırı görülmeli.
4. İzle: arayüzde saha sayfası (ısı haritası, gateway sağlığı), `uv run sunowl collect status`.
5. 48 saat sonra sonuç `docs/pilot/ges01-okuma.md`: tur süresi, hata oranı, kesintiler, word order/harita
   doğrulaması, ayarlanan değerler. IP adresi yazılmaz.

## Durdurma
`Ctrl+C` / `docker compose stop collector`. Okuma inverterin çalışmasını etkilemez; kısıtlama da yazılmadığı için
geri alınacak bir ayar yoktur.
