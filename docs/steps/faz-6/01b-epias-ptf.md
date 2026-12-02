# 01b — EPİAŞ PTF istemcisi (01a altyapısı üzerine)

**Amaç:** Saatlik PTF'nin güvenilir çekilmesi.

**Yapılacaklar**
- PriceProvider arayüzü; EPİAŞ Şeffaflık 2.0 uygulaması: giris.epias.com.tr CAS ile TGT (2 saat, önbellek), PTF servisi, saat dilimi doğru.
- Fiyat tablosu; gün öncesi fiyat yayınlanınca çekme işi (tekrar denemeli); elle fiyat girişi uç noktası (yedek).
- Testler kayıtlı örnek yanıtlarla (ağ yok); gerçek hesap yalnızca kullanıcı .env verirse.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Kurallar.
