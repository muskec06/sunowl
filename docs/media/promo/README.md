# Tanıtım videoları — kaynaklar

Yatırımcı sunumu için üç adet 1080p/30 fps tanıtım videosu. Sahneler HTML'dir; küçük, deterministik bir
zaman çizelgesi (`window.seek(t)`) ile kare kare render edilir. Seslendirme İngilizce, çevrimdışı Piper
(`en_US-ryan-high`); müzik ffmpeg ile üretilir. Ekran görüntüleri çalışan üründen alınır (İngilizce arayüz,
koyu tema). **Veriler simülatördendir** (10 saha × 35 inverter + sayaç + ışınım sensörü); videolarda
"Demo data · simulated fleet" etiketi vardır.

| Video | Senaryo | Süre |
|---|---|---|
| `v1_overview` — yatırımcı özeti (sorun, çözüm, farklar) | `src/v1_overview.json` | ~101 sn |
| `v2_product` — canlı ürün turu | `src/v2_product.json` | ~113 sn |
| `v3_engine` — teknoloji ve güvenlik (mimari, profiller, 5 güvenlik katmanı, sonda, simülatör) | `src/v3_engine.json` | ~96 sn |

MP4'ler ve ekran görüntüleri commit edilmez (boyut); aşağıdaki adımlarla yeniden üretilir.

## Yeniden üretme

Çalışma klasörü: `video/{src,assets,out}`; `tools/` içindekiler `video/` köküne, Piper sesi
`tts/en_US-ryan-high.onnx` (+ `.json`, rhasspy/piper-voices) `video/` ile aynı seviyeye; `pip install piper-tts`.

1. Demo veritabanı (yalnız yerel, simülatör): `createdb sunowl_promo`, sonra
   `uv run python tools/seed.py <dir>/fleet.yaml --fresh` — 6 günlük geçmişi doldurur, rollup yapar, aynı
   sim filosunu canlı sunar (port 15020+, arıza kontrolü 15000). Ardından aynı DB ile
   `sunowl collect --config <dir>/fleet.yaml`, `sunowl api`, `sunowl rollup --watch` ve `pnpm preview`.
2. Senaryo: `sunowl sim-ctl` ile arıza (GES03-INV17 alarm 38, GES07-INV24 yanıtsız); operatör isteği +
   yönetici onayıyla GES05 %30 kısıtlama ve GES04 cos φ −0,97; `/prices/manual` ile bugün/yarın PTF (yarın
   öğlen 0) ve GES06–10 için "Negative-price guard" fiyat kuralı.
3. Ekran görüntüleri: `node tools/cap.cjs <out> ad=/yol` ve `node tools/cap2.cjs <out>` (1920×1080 @2x).
4. `python3 build_audio.py <ad>` → seslendirme, `out/<ad>/timing.js`, müzik + miks.
5. `python3 -m http.server 8800` (`video/` içinde); `node preview.js <ad> <t>…` ile kareler.
6. `node render.js <ad> 30` ve `./mux.sh <ad>` → `out/<ad>/<ad>.mp4`.
