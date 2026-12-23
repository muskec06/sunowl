# ek/18 — Entes sayaç ve ışınım sensörü profilleri

**Amaç:** Tahminle yazılmış iki profilin üretici belgesine göre düzeltilmesi.

**Kapsam:**
- `entes_mpr` (MPR-3xS/4xS) ve yeni `entes_mpr60` (MPR-60S/63) resmî register tablolarından.
- `irradiance_sensor`: IMT Si-RS485…-MB belgesinden; sıcaklık ofseti, olmayan sensör.
- Sürücü: 64 bit sayaç (`u64`), cihazdan okunan kWh/MWh birimi (`sf_step`).

**Kapsam dışı:** Gerçek cihaz, başka marka sensör, reaktif enerji sayaçları.

**Kabul:** Belgedeki örnek değerler testte aynı çözülür; simülatörde üç sayaç profili de okunur.
