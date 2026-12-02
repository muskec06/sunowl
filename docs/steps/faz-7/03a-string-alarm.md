# 03a — String izleme: okuma ve alarm

**Amaç:** Fuse Control Board verisiyle string arızaları.

**Yapılacaklar**
- Board varsa (131=1) 325–369 okuma grubu (profilde blok koşulu `requires`), durum baytları 310–314, 369.
- Simülatörde board (inverterlerin yarısı), string akımları, string/durum biti hata enjeksiyonu.
- String akım dengesizliği (aynı MPPT medyanına göre düşük / açık) ve arıza bitleri → alarm.

**Bitti sayılır:** Sim testleri; push.

**Kapsam dışı:** Board'u olmayan cihazlar; ekran (03b).
