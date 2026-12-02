# 05a — Sayaç ve sensör: cihaz türleri, profiller, simülatör

**Amaç:** Enerji analizörü ve ışınım sensörü cihazlarını okumak. (05-sayac-sensor 05a/05b diye bölündü.)

**Yapılacaklar**
- Cihaz türü 'meter' ve 'weather' (profil `meta.kind` + fleet `kind` + DB `devices.kind`).
- Entes ve Janitza analizör profilleri; genel ışınım sensörü profili.
- Sim sayaç (saha inverter toplamı − kayıp) ve sim sensör; tüketiciler (kısıtlama, rollup, alarm, saha toplamı)
  yalnız inverterleri alır.

**Bitti sayılır:** Sim testleri yeşil; push.

**Kapsam dışı:** Saha çıkış gücü ve PR hesabı (05b); özel sensörler.
