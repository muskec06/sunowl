# Eski devir notları

### faz-4/06-faz4-kapisi — tamam (c6d9ae9)
- Ne var: scripts/gate_faz4.py (sim+collect+api, yetkisiz komut reddi, 350 inverter %30, keepalive, collector SIGKILL, audit zinciri), evals/faz4_gate.json; runner.dispatch_pending (cihaz kesişimine göre paralel/sıralı), DeviceResult.readback_s
- Sonuç: 350/350 doğrulandı 43,8 sn; broadcast gönderim+geri okuma ≤ 4,4 sn; keepalive 150 sn %30 tuttu; collector öldürülünce ilk yükselme 110 sn, tümü %100 153 sn; 10/10 audit zinciri tam
- Çalıştır: uv run python scripts/gate_faz4.py --json evals/faz4_gate.json (~6 dk)
- Karar: D-054
