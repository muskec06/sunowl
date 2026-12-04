# ek/03 — Bakım modu ve alarm susturma (kullanıcı isteği, Faz 10/01 öncesi)

**Amaç:** Devreye alma ve bakımda bildirim yağmurunu ve yanlış performans hesaplarını önlemek.

**Yapılacaklar**
- Bakım penceresi: hedef (saha, gateway, cihaz), başlangıç–bitiş, neden, açan kişi; yalnız operator/admin; audit.
- Etki: alarmlar yine kaydedilir ama "bakımda" işaretlenir, bildirim (Telegram/e-posta) gönderilmez; bitince hâlâ açık olanlar tek özet bildirimle gelir.
- Analitik: bakımdaki süre kullanılabilirlik/PR hesabında ayrı sayılır (planlı duruş).
- Ayrıca tek alarm kodunu süreli susturma (ör. bilinen arızalı string, 7 gün).
- Arayüz: Alarm merkezinde "Bakım" sekmesi, saha/cihaz sayfasında bakım rozeti; TR/EN.
- Testler: bildirim bastırma, süre bitimi, özet, analitik ayrımı, yetki.

**Bitti sayılır:** Testler yeşil (python + web); push.

**Kapsam dışı:** Bakımda kontrol komutlarını engellemek (yazma kilidi ek/02'de); iş emri sistemi.
