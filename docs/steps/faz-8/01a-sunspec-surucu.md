# 01a — SunSpec sürücüsü (keşif + profil üretimi)

**Amaç:** SunSpec modellerini otomatik keşfeden genel sürücü. (01-sunspec 01a/01b diye bölündü.)

**Yapılacaklar**
- 40000 (yoksa 0, 50000) adresinde 'SunS' keşfi, model zinciri gezme.
- Modeller 1, 101/102/103, 111–113, 120–123, 160 → normalize noktalar; ölçek faktörü (SF) çözümü
  codec'te (`Point.scale_sf`).
- Keşiften `Profile` üretimi (bloklar ≤125 register, kimlik = zincir); 123 ile güç kısıtlama,
  geri dönüş süresi (RvrtTms), uzaktan aç/kapa (Conn).

**Bitti sayılır:** Sentetik register haritasıyla testler yeşil; push.

**Kapsam dışı:** Sim SunSpec cihazı ve toplayıcıda kullanım (01b); markaya özel ekler; 700 serisi (704).
