# Eski devir notları

### faz-0/07-faz0-kapisi — tamam (6b028fe)
- Ne var: scripts/gate_faz0.py (profil tabanlı tek seferlik okuyucu: kimlik + hızlı bloklar, truth karşılaştırması), tests/test_faz0_gate.py (küçük filo hızlı, 10×35 slow), evals/faz0_gate.json
- Sonuç: 350/350 cihaz, 5250 değer truth ile eşleşti (CDAB f32 dahil), 1400 istek 5,9 sn, gateway başına eşzamanlılık 1
- Sonraki adımın kullanacağı: gate_faz0.read_gateway kalıbı (tek bağlantı/gateway, sıralı) → Faz 1 gateway worker
- Çalıştır: uv run python scripts/gate_faz0.py
