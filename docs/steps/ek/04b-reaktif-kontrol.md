# ek/04b — Reaktif güç / cos φ kontrolü (kullanıcı isteği; faz-10/03 sonrası)

**Amaç:** EDAŞ/TEİAŞ talebinde güç faktörünü (sabit cos φ veya sabit Q) ayarlayabilmek.

**Yapılacaklar**
- Profil: ABB 5xx reaktif kontrol register'ları (506–513, 516 reset) PDF ile; diğer markalarda varsa (SunSpec model 123/126).
- Komut tipleri `set_cos_phi`, `set_reactive`, `reset_reactive`: komut tablosu, onay, audit, geri okuma ile doğrulama (D-012); güvenli dönüş (reset → cos φ = 1).
- Arayüz: Kontrol ekranında reaktif sekmesi, önizleme ve onay.
- Önce simülatörde; gerçek inverterde tek cihaz denemesi yalnız kullanıcının o oturumdaki açık onayıyla (faz-10/03 kuralları).

**Bitti sayılır:** Sim testleri yeşil; sahada tek inverter doğrulaması (onaylı); push.

**Kapsam dışı:** Otomatik reaktif düzenleme (kapalı döngü PF kontrolü).
