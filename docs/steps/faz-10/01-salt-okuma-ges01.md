# 01 — GES01 salt okuma

**Amaç:** Gerçek sahada ilk okuma (yazma yok).

**Yapılacaklar**
- Ön koşul (kullanıcı): sunucu erişimi, GES01 gateway IP/modeli, tam inverters.json.
- data/fleet.yaml'da GES01 `writes: false` (varsayılan, D-090; sürücü yazmayı reddeder) + collector yalnız okuma modunda (`--read-only`, komut yürütücü kapalı); RS-485 gerçek gecikmeleri ölçülür, tur süresi ayarlanır; word order ve harita doğrulanır.
- Sonuç: docs/pilot/ges01-okuma.md.

**Bitti sayılır:** 48 saat kesintisiz okuma; push.

**Kapsam dışı:** Herhangi bir yazma.
