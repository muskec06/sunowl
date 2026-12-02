# 01b — 2FA (TOTP)

**Amaç:** Hesap ele geçirmeye karşı ikinci faktör (01'in ikinci yarısı).

**Yapılacaklar**
- TOTP (RFC 6238) kayıt/onay/kapatma, yedek kodlar; girişte ikinci adım; org bazında "admin/operatör için zorunlu" ayarı.
- Web: giriş ekranında kod adımı, profil ekranında QR (otpauth URI) ile kurulum.

**Bitti sayılır:** 2FA testleri yeşil (API + web); push.

**Kapsam dışı:** SMS/e-posta kodu, WebAuthn, faturalama.
