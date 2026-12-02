# 01a — Fiyat altyapısı (01-epias-ptf'nin ilk yarısı)

**Amaç:** Saatlik fiyatın saklanması ve çekilmesi için EPİAŞ'tan bağımsız altyapı.

**Yapılacaklar**
- PriceProvider arayüzü (gün → 24 saatlik fiyat, UTC); sentetik sim sağlayıcı (deterministik, açıkça "sim").
- Fiyat tablosu (org, piyasa, saat); elle girilen fiyat otomatik çekilenle ezilmez.
- Çekme işi: gün öncesi fiyat yayın saatinden sonra yarını, eksikse bugünü çeker; tekrar denemeli.
- API: fiyat listesi (viewer), elle fiyat girişi (admin, audit). CLI: `sunowl prices fetch`.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** EPİAŞ HTTP istemcisi (01b), kurallar.
