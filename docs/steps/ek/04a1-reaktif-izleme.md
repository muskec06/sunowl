# ek/04a1 — Reaktif enerji takibi ve ceza uyarısı (backend; ek/04a'nın ilk yarısı)

**Amaç:** Saha sayacından reaktif enerjiyi takip edip EDAŞ reaktif ceza sınırlarına yaklaşmayı önceden uyarmak.

**Yapılacaklar**
- Simülatör sayacı: gece iç tüketim (çekiş sayacı artar) ve kapasitif reaktif güç, gündüz trafo kaynaklı endüktif reaktif.
- Günlük rollup: sayacın 15 dk ortalamalarından, sahanın şebekeden çektiği (ihracat yapmadığı) slotlarda endüktif ve kapasitif reaktif enerji (varh) → `site_daily`.
- Saha ayarı: endüktif / kapasitif sınır (%; varsayılan 20 / 15), fleet.yaml → DB.
- Aylık durum (Europe/Istanbul ay başı): çekilen aktif enerji, reaktif enerjiler, oranlar, sınıra yakınlık.
- Alarm: oran sınırın %80'ine gelince uyarı, aşınca kritik (bildirim outbox); düşünce kapanır.
- API: `GET /sites/{id}/reactive?month=YYYY-MM`.
- Testler: entegrasyon, ay sınırı, alarm eşikleri, API ve çok kiracılık.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Arayüz kartı, raporlar, ABB inverter Q okuma (ek/04a2); reaktif kontrol (ek/04b).
