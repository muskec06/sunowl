# 05 — Modbus gateway simülatörü

**Amaç:** Gerçeğe yakın, testlerde ve demoda kullanılan sanal filo.

**Yapılacaklar**
- packages/sim: pymodbus async TCP sunucu; her 'gateway' bir port, arkasında N slave. Profilden register haritası üretir (aynı YAML).
- Fizik: gün içi güneş eğrisi (tarih/enlem), bulut gürültüsü, nominal güç, sıcaklık, enerji sayaçları artar, heartbeat +1/sn. Zaman hızlandırma (`--speed 60`).
- Kontrol davranışı: 508/512 yazılınca ramp ile hedefe gider (ramp register'ına göre), dynamic timeout dolunca %100'e döner, 515 reset, 180 remote off → state 25, broadcast (slave 0) yazma cevapsız uygulanır.
- RS-485 gerçekçiliği: istek başına ayarlı gecikme (vars. 40 ms), seri kuyruk (gateway başına tek istek), hata enjeksiyonu (cihaz cevapsız, gateway düşük, exception 06 busy, alarm kodu).
- Truth: simülatör kendi ürettiği gerçek değerleri bir dosyaya/uç noktaya yazabilir (analitik testleri için).
- `sunowl sim --sites 10 --inverters 35 --speed 1`.

**Bitti sayılır:** Basit bir pymodbus istemciyle sim'den 4370 ve değişen heartbeat okunuyor; kontrol testleri (ramp, timeout, broadcast) yeşil; push.

**Kapsam dışı:** Diğer markaların simülasyonu (Faz 8'de profil üzerinden).
