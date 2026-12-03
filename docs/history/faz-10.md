# Eski devir notları

### 05-edge-secenegi — tamam (978e394)
- Ne var: docs/edge.md (A/B/C değerlendirmesi, kurulum); writer `spool_every_s` (kesintide periyodik diske yazma, `command_timeout`), collect SIGTERM → düzgün kapanış + spool; core/logs.py `unavailable`, `log_loop_error` (runner/keepalive/alarm tek satır uyarı)
- Sonraki adımın kullanacağı: tests/test_edge.py (slow: gerçek sim + collect, SIGTERM, yeniden oynatma) faz kapısında
- Çalıştır: uv run pytest -q tests/test_edge.py -m "slow or not slow"
- Karar: D-086 (mevcut collector + WireGuard; ingest API ertelendi)
- Açık/sorun: çok kiracılı barındırmada edge için ingest API + token gerekir; kesintide alarm geri yükleme yok
