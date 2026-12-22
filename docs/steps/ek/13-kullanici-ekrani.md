# ek/13 — Kullanıcı yönetimi ekranı

**Amaç:** Yönetici, kuruluşundaki kullanıcıları API'siz yönetebilsin.

**Kapsam:**
- `/users` sayfası (yalnız yönetici): liste, ekleme (geçici şifre bir kez gösterilir), rol, etkin/devre dışı, şifre ve 2FA sıfırlama.
- Kendi rolünü/hesabını bozamaz: her kuruluşta en az bir yönetici kalır.

**Kapsam dışı:** Davet e-postası, saha bazlı yetki.

**Kabul:** pytest, vitest; tarayıcıda ekleme → ilk giriş → şifre değiştirme akışı.
