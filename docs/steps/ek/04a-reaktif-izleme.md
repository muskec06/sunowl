# ek/04a — Reaktif güç izleme ve reaktif ceza takibi (kullanıcı isteği)

**Amaç:** cos φ / reaktif gücü görmek ve EDAŞ reaktif ceza sınırlarına yaklaşmayı önceden uyarmak.

**Yapılacaklar**
- Profiller: ABB TRIO reaktif güç (Q) ve PF alanları (docs/vendors/abb-trio-gt05.md, 200–227 aralığı; doğrulanmamışsa 🔬 işaretli), sayaçlarda mevcut `ac_reactive_power_var`, `cos_phi`; endüktif/kapasitif reaktif enerji sayaçları (varsa).
- Hesap: sayaç bazında aylık (fatura dönemi) endüktif/aktif ve kapasitif/aktif oranları; sınırlar saha ayarında (varsayılan endüktif %20, kapasitif %15 — müşteriyle doğrulanacak).
- Alarm: dönem içi oran sınıra yaklaşınca uyarı, aşınca kritik (bildirim outbox).
- Arayüz: saha sayfasında reaktif kartı (cos φ, oranlar, dönem sonu tahmini), grafiklerde Q; TR/EN. Raporlara reaktif özet.
- Simülatör: Q ve reaktif enerji sayaçları.
- Testler: oran hesabı, dönem sınırı (Europe/Istanbul ay başı), alarm eşikleri.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Reaktif güç / cos φ kontrol yazmaları (ek/04b).
