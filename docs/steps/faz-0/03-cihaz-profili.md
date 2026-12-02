# 03 — Cihaz profili formatı ve codec

**Amaç:** Markadan bağımsız YAML profil şeması ve register çözücü.

**Yapılacaklar**
- Profil şeması (pydantic): meta, transport (fc, address_base), blocks (ad, fc, start, count, group: fast|slow|static), points (ad, adres, tip u16|i16|u32|i32|f32|ascii, word_order, scale, unit, nan_values), enums (state, alarm tabloları), capabilities (set_active_power, reset_active_power, remote_on_off, reset_alarms) ve her yeteneğin yazma adımları + geri okuma noktası.
- Codec: register listesi → normalize nokta değerleri; f32 ABCD/CDAB/BADC/DCBA; NaN/0xFFFF → None.
- Normalize nokta adları sözlüğü (PROJECT §8) ve profil yüklenirken adların kontrolü.
- Testler: her tip/word order için gidiş-dönüş; bilinen float örnekleri.

**Bitti sayılır:** Profil yükleme + codec testleri yeşil; push.

**Kapsam dışı:** Belirli bir markanın profili (04), ağ kodu.
