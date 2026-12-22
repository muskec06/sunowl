# ek/10 — Etiket hedefi tek sahayla sınırlı

**Amaç:** "Etiket" hedefli komut, sahası seçili olduğu hâlde etiketi taşıyan tüm sahalara gidiyordu; yanlışlıkla geniş kısıtlamayı önlemek.

**Kapsam:**
- Hedef `{site_id, tag}`: yalnız o sahanın etiketli inverterleri. `site_id`'siz etiket reddedilir (422).
- Çözümleyen her yer (önizleme, yazma kilidi, yürütücü, kapsam metni, inverter sayfası hedefi) aynı kuralı uygular.
- Arayüz seçili sahayı gönderir; onay ve denetim metninde saha adı görünür.

**Kapsam dışı:** Birden çok sahaya tek komut; plan kurallarının etiketi (kendi saha listesi var, cihaz listesi üretir).

**Kabul:** İki sahada aynı etiket varken yalnız seçili saha etkilenir; pytest, vitest.
