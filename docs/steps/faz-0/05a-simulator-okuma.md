# 05a — Simülatör: okuma ve fizik

**Amaç:** Profilden üretilen, gerçeğe yakın değerler veren sanal filo.

**Yapılacaklar**
- sunowl/sim: pymodbus async TCP sunucu; her 'gateway' bir port, arkasında N slave. Register haritası aynı profil YAML'ından üretilir.
- Fizik: gün içi güneş eğrisi (tarih/enlem), bulut gürültüsü, nominal güç, sıcaklık, artan enerji sayaçları, heartbeat +1/sn. Zaman hızlandırma (`--speed 60`), sabit tohum (`--seed`) ile tekrarlanabilir.
- RS-485 gerçekçiliği: istek başına ayarlı gecikme (vars. 40 ms), gateway başına seri kuyruk (aynı anda tek istek).
- Truth: simülatör ürettiği gerçek değerleri dosyaya/uç noktaya yazar (sonraki fazların ölçümü için).
- `sunowl sim --sites 10 --inverters 35 --speed 1`.

**Bitti sayılır:** pymodbus istemciyle sim'den 4370, değişen heartbeat ve truth ile eşleşen f32 değerler okunuyor; push.

**Kapsam dışı:** Yazma/kontrol davranışı ve hata enjeksiyonu (05b).
