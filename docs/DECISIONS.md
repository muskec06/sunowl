# Kalıcı kararlar

Her oturum okur. Tek satır: `D-NNN | tarih | adım | karar | gerekçe`.
Değişen karar silinmez, sonuna "→ D-MMM ile değişti" eklenir.

| No | Tarih | Adım | Karar | Gerekçe |
| --- | --- | --- | --- | --- |
| D-001 | 2026-12-02 | planlama | Sistem sıfırdan yazılır; eski script yalnızca saha bilgisi kaynağı | Ürün kalitesi, test edilebilirlik |
| D-002 | 2026-12-02 | planlama | Python 3.12 + uv workspace + FastAPI + pymodbus async; web React+TS | Ekip Python biliyor; tek dil backend |
| D-003 | 2026-12-02 | planlama | Tek merkezi sunucu, gateway'lere LAN/VPN | Kullanıcı tercihi; 10 gateway |
| D-004 | 2026-12-02 | planlama | PostgreSQL 16 + TimescaleDB tek veritabanı (config+ölçüm+komut) | Az parça, düşük yük |
| D-005 | 2026-12-02 | planlama | Mesaj kuyruğu yok; Postgres LISTEN/NOTIFY. Edge kurulumu Faz 9'da değerlendirilir | Basitlik |
| D-006 | 2026-12-02 | planlama | Gateway başına tek bağlantı ve tek istek kuyruğu; komutlar öncelikli | RS-485 yarı çift yönlü |
| D-007 | 2026-12-02 | planlama | Varsayılan kısıtlama: dynamic mode + keepalive (yazılım düşerse %100) | Arızada üretim kaybını önleme; site ayarı ile değişir |
| D-008 | 2026-12-02 | planlama | Cihaz bilgisi YAML profillerde; normalize nokta adları | Çok marka, çekirdeğe dokunmadan |
| D-009 | 2026-12-02 | planlama | ABB'de yeni API (501/502/508/512/515) birincil, eski (210/212/215) opsiyonel | Belge GT05; çift yazma yok |
| D-010 | 2026-12-02 | planlama | Tüm geliştirme/test simülatörle; gerçek cihaz yalnız Faz 10'da kullanıcı onayıyla | Saha güvenliği |
| D-011 | 2026-12-02 | planlama | Her kayıtta org_id; roller viewer/operator/admin | Ürünleşme (satış) hedefi |
| D-012 | 2026-12-02 | planlama | Yazma yalnızca komut tablosu üzerinden; her yazma geri okunarak doğrulanır, audit'e girer | İzlenebilirlik, güvenlik |
| D-013 | 2026-12-02 | planlama | EPİAŞ istemcisi arayüz arkasında; elle fiyat girişi yedek | API koşulları değişebilir |
| D-014 | 2026-12-02 | planlama | Çalışma adı "SunOwl" | PlanOwl ailesi; marka sorgusu Faz 9 |
| D-015 | 2026-12-02 | planlama | drivers, collector ve control paketlerinde pyright strict | Gerçek cihaza yazan kodda hata payını azaltmak |
| D-016 | 2026-12-02 | planlama | Mobil için önce PWA (kurulabilir web + bildirim); yerel mobil uygulama yok | Tek kod tabanı |
| D-017 | 2026-12-02 | planlama | Grafana/ThingsBoard/Node-RED üzerine kurulmaz; arayüz ve çekirdek kendi kodumuz | AGPL/marka bağımlılığı yok; ürün farkı arayüz |
