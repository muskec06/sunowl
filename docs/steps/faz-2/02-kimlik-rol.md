# 02 — Kimlik ve roller

**Amaç:** Kullanıcı girişi, roller, org izolasyonu.

**Yapılacaklar**
- Kullanıcı/şifre (argon2), JWT erişim + yenileme token'ı (httpOnly cookie), roller viewer/operator/admin, org_id her sorguda zorunlu.
- `sunowl user add` CLI; ilk admin kurulumu.
- Testler: rolsüz/yanlış org erişimi 404/403.

**Bitti sayılır:** Yetki testleri yeşil; push.

**Kapsam dışı:** SSO/2FA (Faz 9).
