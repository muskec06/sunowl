# ek/15 — Bildirim kuralları ekranı

**Amaç:** Yönetici kime, hangi alarmın, ne zaman gideceğini `fleet.yaml` düzenlemeden ayarlayabilsin.

**Kapsam:**
- API: `GET/PUT /org/notify` (sürüm denetimli), `POST /org/notify/test`; yalnız yönetici, denetim kaydı.
- Web'de kaydedilen ayar `fleet.yaml`'ın yerine geçer; notifier yeniden başlatılmadan alır.
- `/notifications` sayfası: kurallar (kanal, alıcılar, önem, sahalar, saatler, eskalasyon), sessiz saatler, günlük özet, deneme mesajı, kanal durumu.

**Kapsam dışı:** Telegram/SMTP gizli bilgileri (`.env`'de kalır), rapor e-posta listeleri, gönderim geçmişi ekranı.

**Kabul:** pytest, vitest; tarayıcıda kural ekleme ve notifier'ın yeni kuralı uygulaması.
