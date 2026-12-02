# Arşivlenmiş kararlar

| No | Tarih | Adım | Karar | Gerekçe |
| --- | --- | --- | --- | --- |
| D-002 | 2026-12-02 | planlama | Python 3.12 + uv workspace + FastAPI + pymodbus async; web React+TS | Ekip Python biliyor; tek dil backend → workspace kısmı D-019 ile değişti |
| D-056 | 2026-12-02 | faz-5/02 | Alarm merkezi: GET /alarms (site/cihaz/önem/durum open|acked|active|closed|all, before_id sayfalama), /alarms/summary (saha başına aktif sayılar, filo kartında "(N kritik)"), onay (operator, idempotent) ve notlar (events.data.notes, 1000 karakter); her ikisi audit'e (alarm.acked, alarm.note); /events yer tutucusu /alarms ile değişti | Ayrı not tablosu gereksiz; onay/not izlenebilirliği audit_log'da |
| D-067 | 2026-12-02 | faz-7/02 | Performans (ışınım sensörü yok → PR yok): 15 dk dilimde cihaz W/kW / aynı sahadaki kısıtsız ve çalışan akranların medyanı; yalnız ≥ 3 akran ve medyan ≥ 200 W/kW olan dilimler; günlük toplamlar energy_daily.perf_yield/perf_ref, dönem indeksi = toplamların oranı; kronik = indeks < 0,95 ve günlerin ≥ %60'ında eşik altı, en az 3 gün; /analytics/performance + web /analytics (aylık saha enerjisi + liste) | Bulut ve mevsim akranlarda ortak, oran onları götürür; tek kötü gün kronik değildir → D-071 ile değişti (kendi tabanına göre) |
