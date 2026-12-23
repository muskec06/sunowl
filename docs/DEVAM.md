# Yeni oturumda devam

Bu repo kendi kendini anlatır: kurallar CLAUDE.md'de, durum docs/STATUS.md'de, kararlar docs/DECISIONS.md'de.
Sohbet geçmişi taşınmaz; gerekmez.

1. claude.ai/code'da (veya Claude Code'da) bu depoyla yeni oturum açın (dal: main).
2. Aşağıdaki istemi yapıştırın.

```
CLAUDE.md'deki çalışma düzenine uy. Önce `bash scripts/setup.sh` çalıştır (yoksa bu
adım onu kuracak). docs/STATUS.md'deki sıradaki adımı uygula. Kotan dolana kadar adım
adım devam et; her adımda hızlı test + ruff + pyright, commit ve main'e push et (push
olmazsa yalnız commit). Kararları kendin ver, DECISIONS.md'ye yaz. Şu durumlarda dur
ve sor: gerçek sahaya erişim (okuma dahil), gerçek cihaza yazma, ürün/maliyet/dış
hizmet kararı. Onay yoksa yalnızca simülatörle çalış. Son mesaj en fazla 10 satır.
```

Faz 10 (pilot) için ayrıca yazın: sunucu erişimi (VPN/LAN), gateway IP'leri ve modeli,
tam inverters.json (10 saha), hangi sahada salt okuma ile başlanacağı. IP'leri sohbete yazmayın; `data/` altına koyun.
Diğer markalar için gereken belgeler: docs/vendors/ihtiyac-listesi.md.
