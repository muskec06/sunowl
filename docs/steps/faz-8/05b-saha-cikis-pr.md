# 05b — Saha çıkış gücü ve PR

**Amaç:** Sayaç ve ışınım sensörünü analitiğe bağlamak.

**Yapılacaklar**
- Saha özeti/canlı: sayaç varsa saha çıkış gücü (ihracat) ve inverter toplamı yan yana, kayıp %.
- Günlük özet: saha sayaç enerjisi (ihracat/ithalat) ve sensörden ışınım (kWh/m²) → PR = E_AC / (P_STC × H_POA / 1000).
- Rapor ve analitik ekranında PR (sensör yoksa akran oranı kalır).

**Bitti sayılır:** Sim testleri (sayaç ≈ toplam × (1 − kayıp), PR beklenen aralıkta); push.

**Kapsam dışı:** Özel sensörler; sıcaklık düzeltmeli PR.
