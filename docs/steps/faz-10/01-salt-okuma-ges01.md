# 01 — GES01 salt okuma

**Amaç:** Gerçek sahada ilk okuma (yazma yok).

**Yapılacaklar**
- Ön koşul (kullanıcı): sunucu erişimi, GES01 gateway IP/modeli, tam inverters.json.
- Collector yalnız okuma modunda (`--read-only`, komut yürütücü kapalı); RS-485 gerçek gecikmeleri ölçülür, tur süresi ayarlanır; word order ve harita doğrulanır.
- Sonuç: docs/pilot/ges01-okuma.md.

**Bitti sayılır:** 48 saat kesintisiz okuma; push.

**Kapsam dışı:** Herhangi bir yazma.
