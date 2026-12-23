# ek/20 — Solis, Growatt ve GoodWe profillerinin resmî belgeyle karşılaştırılması

**Amaç:** Kalan üç inverter profili üretici belgesiyle uyuşsun.

**Kapsam:**
- Solis: şebeke bağlantılı inverter haritası (3xxx), arıza kodları, string/MPPT, kontrol adresleri.
- Growatt: PV3–8, string akımları, uyarı kodları, sınırın kaydedilme ayarı (holding 2).
- GoodWe: belge bulunursa karşılaştırma; bulunmazsa çalışan açık kaynakla ve kaynağı yazılarak.
- Belgenin istediği istek aralığı (`transport.min_interval_ms`).

**Kapsam dışı:** Yeni aileler (Solis < 50 kW, Growatt TL-X, GoodWe MT/SMT), gerçek cihaz.

**Kabul:** Belgedeki örnek mesaj adresleri testte; hızlı ve yavaş testler ile karışık marka kapısı yeşil.
