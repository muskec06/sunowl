# Eski devir notları

### 01a-sunspec-surucu — tamam (95c4ffe)
- Ne var: drivers/sunspec.py (discover, build_profile, discover_profile, ModelRef, model_points); profile `Point.scale_sf`; codec `apply_sf`, `decode_block(..., known)`, `encode_point(..., sf)`; poller SF'leri `known`'da tutar
- Sonraki adımın kullanacağı: `await discover_profile(read)` → Profile (FC03, address_base 0, id `sunspec_<modeller>`); sim için `encode_point(p, v, order, sf)`
- Çalıştır: uv run pytest -q tests/test_sunspec.py
- Karar: D-072 (profil keşiften; SF her okumada; 123 ile kısıtlama, RvrtTms 600 s)
- Açık/sorun: model ofsetleri bellekten (SunSpec referansı) — pilotta gerçek haritayla doğrula; 124 ve 704 eşlenmedi
