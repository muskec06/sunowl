# 01 — Alarm motoru

**Amaç:** Cihaz durumlarından ve kurallardan alarm üretmek.

**Yapılacaklar**
- Kaynaklar: profil alarm kodu (E/W), state değişimleri, haberleşme kaybı, düşük performans (akran medyanının %X altında, güneşli saatte), izolasyon direnci eşiği, sıcaklık.
- Alarm yaşam döngüsü: açık → onaylandı → kapandı; tekrarları birleştirme; gece (güneş yok) bastırma.

**Bitti sayılır:** Sim hata enjeksiyonuyla testler yeşil; push.

**Kapsam dışı:** Bildirim kanalı.
