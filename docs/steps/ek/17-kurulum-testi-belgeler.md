# ek/17 — Kurulum testi ve belge güncellemesi

**Amaç:** Docker kurulumu güncel kodla yeniden denensin; özellik belgeleri bugünkü durumu anlatsın.

**Kapsam:**
- `scripts/install_test.py` güncel kodla; ek kontroller: oturum yenileme, denetim kaydında gerçek istemci IP'si
  (uydurma `X-Forwarded-For` etkisiz), çöken veya yeniden başlayan servis.
- Bulunan hataların düzeltilmesi ve kurulum testinin CI'da çalışması.
- `OZELLIKLER.md`, `kontrol-ve-bildirim.md`, `MIMARI.md`, `DEVAM.md` güncellemesi.
- Diğer markalar için gereken bilgi listesi: `docs/vendors/ihtiyac-listesi.md`.

**Kapsam dışı:** Gerçek saha, gerçek SMTP/Telegram, marka profillerinin değiştirilmesi.

**Kabul:** Kurulum testi `pass: true`; imajda eksik paket ya da çöken servis yok; hızlı ve yavaş testler yeşil.
