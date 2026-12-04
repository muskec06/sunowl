# ek/04b3 — Reaktif kontrol: sahada tek inverter (faz-10/03 sonrası)

**Amaç:** 04b1 komutlarını gerçek bir inverterde doğrulamak.

**Yapılacaklar**
- Yalnız kullanıcının o oturumdaki açık onayıyla, tek inverterde: okunan Q (301) işaretinin profil varsayımıyla
  (negatif = kapasitif, ölçek −1) uyumu; `set_power_factor` 0,98 → sayaçta cos φ değişimi → `reset_reactive`.
- Sonuç docs/pilot/'a; profil gerekirse düzeltilir.

**Bitti sayılır:** Sahada onaylı doğrulama; push.

**Kapsam dışı:** Saha geneli reaktif ayar.
