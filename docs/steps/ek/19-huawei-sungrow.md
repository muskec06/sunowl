# ek/19 — Huawei ve Sungrow profillerinin resmî belgeyle karşılaştırılması

**Amaç:** İki inverter profilindeki adres, ölçek, durum ve alarm kodları üretici belgesiyle birebir olsun.

**Kapsam:**
- Huawei: tanımsız adrese taşan okuma blokları, eksik durum/arıza kodları, alarm bitlerinden alarm üretme.
- Sungrow: MPPT9–12 ve string 19–24, olmayan girişler, arıza kodunun geçerlilik durumu, tam kod listesi, model kodları.
- Profil şeması: kod aralığı (`"548-563"`), `alarms.valid_states`, `alarms.bits`.

**Kapsam dışı:** Kontrol komutlarının değiştirilmesi, reaktif güç, gerçek cihaz.

**Kabul:** Belgedeki tablolarla karşılaştırma temiz; hızlı ve yavaş testler yeşil.
