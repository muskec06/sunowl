# 05b — Simülatör: kontrol ve hata enjeksiyonu

**Amaç:** Kontrol ve arıza senaryolarının sim'de test edilebilmesi.

**Yapılacaklar**
- Kontrol: 508/512 yazılınca ramp ile hedefe gider (ramp register'ına göre); dynamic timeout dolunca %100'e döner; 515 reset; 180 remote off → state 25; 181 alarm reset.
- Broadcast (slave 0) yazma: cevapsız, tüm slave'lere uygulanır.
- Hata enjeksiyonu (CLI/uç nokta): cihaz cevapsız, gateway kapalı, exception 06 busy, alarm kodu, düşük performanslı inverter, yavaş hat.
- Testler hızlandırılmış zamanla: ramp, timeout dönüşü, broadcast, her hata tipi.

**Bitti sayılır:** Kontrol ve hata testleri yeşil; push.

**Kapsam dışı:** Diğer markaların simülasyonu (Faz 8'de profil üzerinden).
