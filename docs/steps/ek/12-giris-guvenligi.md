# ek/12 — Giriş güvenliği

**Amaç:** Satıştan önce hesap güvenliğindeki açıkları kapatmak (2026-12-22 değerlendirmesi).

**Kapsam:**
- Varsayılan/örnek/kısa `SUNOWL_JWT_SECRET` ile sunucu dışarıya açılmaz; yalnız yerelde (127.0.0.1) rastgele anahtarla çalışır.
- Şifre denemesi sınırı (hesap + IP); gerçek istemci IP'si Caddy arkasında da görülür.
- Şifre değiştirme (kullanıcı) ve sıfırlama (yönetici: geçici şifre; sunucuda komut satırı). Geçici şifreyle girişte değiştirme zorunlu.
- Çıkış ve şifre değişimi eski oturumları gerçekten kapatır.
- Oturum yenileme web'de çalışır (çerez yolu `/api/auth` ile uyuşmuyordu; oturum 15 dakikada düşüyordu).

**Kapsam dışı:** E-postayla sıfırlama (gerçek SMTP yok), SSO, kullanıcı yönetimi ekranı (ek/13).

**Kabul:** pytest, vitest; gerçek tarayıcıda süresi dolan oturumun kendiliğinden yenilenmesi.
