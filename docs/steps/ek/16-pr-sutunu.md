# ek/16 — Analiz sayfasında PR sütunu

**Amaç:** Sahaların aylık performans oranı (PR, D-078) rapor indirmeden Analiz tablosunda görülsün.

**Kapsam:**
- `/analytics/energy` satırlarında ve toplamda `pr`, `pr_days`; hesap PDF/Excel raporuyla ortak fonksiyondan.
- Dönem PR'ı günlerin ortalaması değil: ΣE / Σ(kWp × H), yalnız PR'ı olan günlerle.
- Web: PR sütunu; ışınım sensörü olmayan saha "–"; toplam ya da ay eksik veriye dayanıyorsa belirtilir.

**Kapsam dışı:** Sıcaklık düzeltmeli PR, PR grafiği, inverter bazında PR.

**Kabul:** pytest (rapor ile aynı değer), vitest; tarayıcıda masaüstü ve telefon.
