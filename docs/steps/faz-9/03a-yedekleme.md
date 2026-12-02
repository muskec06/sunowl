# 03a — Yedekleme ve yapılandırılmış log

**Amaç:** Veri güvenliği (03'ün ilk yarısı).

**Yapılacaklar**
- `sunowl backup run|verify|watch`: pg_dump -Fc + manifest (sha256, şema sürümü, tablo sayımları aynı anlık görüntüden), saklama (günlük/haftalık), compose `backup` servisi (her gece).
- Geri yükleme testi: yedeği geçici veritabanına aç, şema sürümü ve tablo sayımları manifestle aynı mı.
- Yapılandırılmış log: `SUNOWL_LOG_FORMAT=json` (compose'ta varsayılan), tüm süreçler aynı kurulum.

**Bitti sayılır:** Geri yükleme testi yeşil; push.

**Kapsam dışı:** pgBackRest/WAL arşivi (PITR), uzak depoya kopya, metrikler ve sağlık ekranı (03b).
