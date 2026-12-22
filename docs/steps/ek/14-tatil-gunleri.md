# ek/14 — Tatil günleri ekranı

**Amaç:** Takvim kurallarının "tatilde uygulama / yalnız tatilde" seçeneği web'den kullanılabilsin (motor D-060'ta hazırdı).

**Kapsam:**
- API: `GET/POST /holidays`, `DELETE /holidays/{day}` (yazma yönetici + denetim kaydı).
- Plan sayfası: tatil listesi, tarih aralığı ekleme, seçilen yılın sabit resmî tatillerini ekleme; kural formunda tatil seçimi.
- Kural düzenlenirken formda görünmeyen alanlar (geçerlilik tarihi, istisna günü) korunur.

**Kapsam dışı:** Dini bayram tarihlerini otomatik bulma (kullanıcı girer), yarım gün (arife), sahaya özel tatil.

**Kabul:** pytest, vitest; tarayıcıda tatil eklenince planın değişmesi.
