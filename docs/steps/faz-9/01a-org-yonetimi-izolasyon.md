# 01a — Org yönetimi, sınırlar, izolasyon testleri

**Amaç:** Birden fazla firmayı güvenle barındırmak (01'in ilk yarısı).

**Yapılacaklar**
- orgs: active, max_sites, max_devices, max_users (migration 0015); `sunowl org add|list|limits|suspend|resume` (platform işletmecisi, sunucu kabuğu).
- Sınırlar: config sync saha/cihaz, kullanıcı eklemede kullanıcı sayısı; askıdaki org'da giriş/yenileme/istek reddi.
- API: GET /org (kendi org'u: sınırlar + kullanım), POST /users, PUT /users/{id}/active (admin, kendi org'u).
- İzolasyon testi: OpenAPI'deki HER uç, B org'unun kimlikleriyle A kullanıcısı → 404/403/boş; yol/sorgu parametresi eşlemesi eksikse test kırmızı; WebSocket: B sahasına abonelik veri vermez.

**Bitti sayılır:** İzolasyon testleri yeşil; push.

**Kapsam dışı:** 2FA (01b), faturalama, web org ekranı.
