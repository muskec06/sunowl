# ek/07 — Kontrol arızalarının yalıtımı

**Amaç:** 2026-12-22 incelemesinde simülatörde doğrulanan üç kontrol hatasını sahaya çıkmadan gidermek.

**Kapsam:**
- Keepalive: susan bir saha, diğer sahaların dynamic limitinin zaman aşımına düşmesine yol açmaz.
- Toplayıcı durunca `sent` kalan komut kapanır; scheduler o cihazlarla çalışmayı sürdürür.
- Devre dışı (hatta takılı olabilir) inverter broadcast ile komut almaz.

**Kapsam dışı:** giriş denemesi sınırı, şifre değiştirme/sıfırlama; fleet.yaml'da hiç olmayan cihazlar (broadcast'i duyar; saha envanteri 01b/02'de doğrulanır).

**Kabul:** tests/test_control_isolation.py (eski kodda kırmızı); mevcut testler yeşil.
