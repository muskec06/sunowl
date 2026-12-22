# ek/08 — Arayüzde güven sorunları

**Amaç:** 2026-12-22 arayüz değerlendirmesinde bulunan, operatörü yanıltabilecek dört sorunu gidermek (kullanıcı isteği).

**Kapsam:**
- Onay bekleyen komut hangi sahayı, kaç inverteri ve ne kadar gücü etkilediğini gösterir; onay iki adımlıdır.
- Etkin güç limiti genel bakış kartında ve saha sayfasında görünür.
- Sunucu hatası "her şey yolunda" veya "veri yok" gibi gösterilmez; yeniden deneme düğmesi vardır.
- Saha durumu en ağır alarmı izler (kritik → Arıza, uyarı → Uyarı); alarm listesiyle aynı dili konuşur.

**Kapsam dışı:** Sahalar sayfası, 404, mobil düzen, çeviri eksikleri (ek/09); giriş güvenliği.

**Kabul:** vitest ve pytest'te her madde için test; simülatör filosuyla ekranda doğrulama.
