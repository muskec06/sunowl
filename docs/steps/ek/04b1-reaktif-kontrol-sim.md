# ek/04b1 — Reaktif güç / cos φ kontrolü: profil, komutlar, simülatör

**Amaç:** EDAŞ/TEİAŞ talebinde güç faktörünü (sabit cos φ) veya sabit Q'yu komut tablosundan ayarlayabilmek.

**Yapılacaklar**
- Profil: ABB yeni API 501/502/506/511/513/516 (PDF rev1.6 s.6–8), inverter Q okuma (301), ayar okuma (506–514).
- Tipli komut adımları (u16/i16/f32) ve geri okuma; komut tipleri `set_reactive`, `set_power_factor`, `reset_reactive`
  (permanent, onay gerekli; reset → cos φ = 1).
- Simülatör: Q sabit / PF sabit fiziği, reset, sayaç Q'suna inverter katkısı.

**Bitti sayılır:** Sim testleri yeşil; push.

**Kapsam dışı:** Arayüz (04b2), gerçek inverter (04b3), dynamic mod, kapalı döngü PF kontrolü.
