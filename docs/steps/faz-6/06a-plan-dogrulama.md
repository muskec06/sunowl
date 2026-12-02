# 06a — Plan doğrulama kapısı (06-faz6-kapisi'nin ilk yarısı)

**Amaç:** Planların elle (bağımsız) hesaplananla aynı olduğunu ölçmek.

**Yapılacaklar**
- Kayıtlı 7 günlük PTF (EPİAŞ hesabı gelene kadar sentetik sim fiyatı, dosyada saklı) + gerçekçi kural seti
  (PTF kademeleri + histerezis + en az süre, takvim, tatil, etiket, öncelik) ile 10×35 filo planı.
- Bağımsız referans hesap (kapı betiğinde ayrı yazılmış) ile cihaz × 15 dk dilim karşılaştırması: fark 0.

**Bitti sayılır:** Kapı raporu (evals/faz6_gate_plan.json); push.

**Kapsam dışı:** Sim'de canlı otomatik mod ve scheduler durunca dönüş (06b).
