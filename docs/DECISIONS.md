# Kalıcı kararlar

Her oturum okur. Tek satır: `D-NNN | tarih | adım | karar | gerekçe`.
Değişen karar silinmez, sonuna "→ D-MMM ile değişti" eklenir.

| No | Tarih | Adım | Karar | Gerekçe |
| --- | --- | --- | --- | --- |
| D-001 | 2026-12-02 | planlama | Sistem sıfırdan yazılır; eski script yalnızca saha bilgisi kaynağı | Ürün kalitesi, test edilebilirlik |
| D-002 | 2026-12-02 | planlama | Python 3.12 + uv workspace + FastAPI + pymodbus async; web React+TS | Ekip Python biliyor; tek dil backend → workspace kısmı D-019 ile değişti |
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
| D-018 | 2026-12-02 | planlama | Geliştirme/test yerel PostgreSQL ile (scripts/setup.sh, Docker yok); TimescaleDB isteğe bağlı, rollup arayüzü iki yolu da destekler | Claude Code konteyneri geçici ve Docker'sız; müşteride Timescale'siz kurulum da mümkün |
| D-019 | 2026-12-02 | planlama | uv workspace yerine tek paket `sunowl/` + alt paketler; tek Docker imajı, süreçler CLI alt komutu | Daha az dosya ve token; hardforge'da iyi çalıştı |
| D-020 | 2026-12-02 | planlama | Testler hızlı/`slow` ayrılır; adımda hızlı testler, slow yalnız ilgili adımda ve faz kapısında | Oturum süresi ve token |
| D-021 | 2026-12-02 | planlama | Performans etkileyen değişiklik `sunowl bench` temeliyle (evals/bench_baseline.json) kabul edilir; tek koşuyla karar verilmez | Ölçülebilir kabul |
| D-022 | 2026-12-02 | planlama | Ürün/maliyet/dış hizmet kararı gereken yerde oturum durur ve sorar | Kullanıcı kararı |
| D-023 | 2026-12-02 | faz-0/01 | ruff: RUF001-003 kapalı, satır 120; pyright strict dışı paketlerde "standard"; hızlı kapı `bash scripts/check.sh` | Türkçe metinler; token disiplini (loglar /tmp/check-*.log) |
| D-024 | 2026-12-02 | faz-0/03 | Profil: nokta adları normalize sözlükte (drivers/points.py) veya `x_` önekli; birim addan denetlenir. Profil dosya adı = meta.id = fleet `profile` alanı. Yetenek = varyantlar (mode dynamic/permanent, legacy) + yazma adımları ("$param", "$param*k") + geri okuma | Markadan bağımsız çekirdek; D-012 doğrulaması profilde tanımlı |
| D-025 | 2026-12-02 | faz-0/04 | ABB profil id `abb_trio_gt05`; float word order varsayılanı CDAB; toplam enerjiler kWh→Wh (scale 1000); durum/alarm tabloları Aurora protokol tablolarından, pilotta PDF ile doğrulanacak; reset_alarms geri okumasız (181 kendiliğinden 0) | Eski saha scripti CDAB ile çalıştı; PDF repoda yok |
| D-026 | 2026-12-02 | faz-0/05a | Simülatör Modbus TCP sunucusu kendi asyncio kodumuz (sunowl/sim/gateway.py; FC3/4/6/16, broadcast, 0x0B); pymodbus yalnız istemci tarafında | pymodbus 3.16 sunucu datastore API'si deprecated/v4'te değişiyor; gecikme, seri kuyruk, hata enjeksiyonu tam kontrol |
| D-027 | 2026-12-02 | faz-0/05a | Sim fiziği zamanın saf fonksiyonu (Haurwitz açık gök + tohumlu sinüs bulut); yalnız enerji sayaçları entegre edilir; profilde `sim:` bölümü (durum kodları, holding varsayılanları) | Okuma sıklığından bağımsız, tekrarlanabilir truth; sim markadan bağımsız |
| D-028 | 2026-12-02 | faz-0/05b | Sim kontrol semantiği profilde `sim.control` (rol→adres); hata enjeksiyonu JSON-satır kontrol portu (vars. 15000, `sunowl sim-ctl`); cevapsız cihaz = gateway 0x0B | HTTP bağımlılığı yok; marka değişince yalnız profil |
| D-029 | 2026-12-02 | faz-0/06 | Eski inverters.json formatı belgesiz: içe aktarıcı alan takma adlarıyla toleranslı (tek/çoklu/saha-eşlemesi/çıplak liste); eksik preset → 100/50/30 + uyarı, eksik nominal_kw → 27.6 + uyarı; tekrar eden slave_id veya geçersiz değer → hata, dosya yazılmaz | Gerçek dosya Faz 10'da gelir; sessiz yanlış config yerine açık hata |
| D-030 | 2026-12-02 | faz-1/01 | Toplayıcı ham Modbus'a yalnız drivers/transport.py (pymodbus, reconnect_delay=0) üzerinden erişir; yeniden bağlanma/geri çekilme GatewayWorker'da. Cihaz hatası = timeout veya 0x0A/0x0B; gateway kopması cihaz hatası sayılmaz | Tek yerde kontrol; gateway arızası 35 cihazı yanlışlıkla offline yapmasın |
| D-031 | 2026-12-02 | faz-1/02 | Okuma periyotları Fleet.polling (vars. fast 10 sn, slow 60 sn, static 1 sa, optional kapalı), gateway bazında override; tur taşarsa kaçan turlar atlanır; Reading.device_id şimdilik "<gateway>/<slave>" | Sade config; DB id'leri faz-1/03'te |
| D-032 | 2026-12-02 | faz-1/03 | measurements geniş tablo (16 float + state/inverter_state/alarm kolonu, kalanı extra jsonb), PK (ts, device_id); Timescale varsa 0002 migration'ı hypertable + 5m/1h/1d cagg + 7 gün sıkıştırma + 400 gün ham saklama kurar, yoksa atlar; rollup kovaları UTC | Sık sorgulanan noktalar kolon; Timescale'siz kurulum aynı arayüzle |
| D-033 | 2026-12-02 | faz-1/03 | `config sync` upsert eder; YAML'dan çıkan saha/gateway pasif, cihaz enabled=false olur, hiçbir şey silinmez | Ölçüm geçmişi korunur |
| D-034 | 2026-12-02 | faz-1/04 | Yazıcı asyncpg COPY → geçici tablo → INSERT ON CONFLICT DO NOTHING (tekrar oynatma güvenli); DB yokken bellek (vars. 100k satır) + data/spool JSONL; kalıcı SQL/kodlama hatası batch'i rejected-*.jsonl'e karantina; static grup ölçüme değil device_status.static_info'ya | Kayıpsız ve tıkanmayan yazma |
| D-035 | 2026-12-02 | faz-1/05 | Cihaz online/offline durumunun tek kaynağı worker sağlığı (HealthMonitor → HealthStore → device_status); yazıcı yalnız "değer geldi = online, last_seen" günceller. Sağlık her 5 sn, gateway_health tablosunda gateway başına son durum; olaylar events(kind='comm') | Gateway kesintisi cihazları yanlışlıkla offline göstermesin (D-030 ile tutarlı) |
| D-036 | 2026-12-02 | faz-1/06 | `sunowl bench`: süreç içi sim+toplayıcı+yazıcı, ayrı `<db>_bench` veritabanı; temel evals/bench_baseline.json (10×35, 120 sn, 2 koşu); kıyasta p95 tur, hata oranı, satır/sn için %20 tolerans, veri kaybı > 0 her zaman gerileme | D-021'in uygulanışı |
| D-037 | 2026-12-02 | faz-2/02 | Kimlik: argon2 şifre, HS256 JWT (erişim 15 dk, yenileme 7 gün) httpOnly çerezde (yenileme path=/auth, SameSite=strict) veya Bearer; rol hiyerarşisi viewer<operator<admin; başka org'un kaynağı 404 (varlığı sızmaz), rol yetersiz 403; bir org'un ilk kullanıcısı admin | Web + betik erişimi; çok kiracılı izolasyon |
| D-038 | 2026-12-02 | faz-2/03 | Zaman serisi kovası otomatik: ≤6 sa ham, ≤3 gün 5 dk, ≤60 gün 1 sa, üstü 1 gün; en fazla 5000 nokta (aşarsa 422); sayaçlar (energy_*) kovada max, diğerleri ortalama; extra jsonb noktaları da sorgulanabilir; olaylarda before_id imleçli sayfalama | Grafik için yeterli çözünürlük, sınırlı yük |
| D-039 | 2026-12-02 | faz-2/04 | Canlı akış: /ws (çerez veya ?token= erişim JWT), istemci {"subscribe":[saha]} gönderir → snapshot, sonra yalnız değişen alanlarla delta; kaynak tek LISTEN 'live' bağlantısı, 1 sn birleştirme; HealthStore da durum değişiminde NOTIFY eder; yavaş istemcide kuyruk (100) taşarsa delta düşer, yeniden abonelik senkronlar | Düşük bant genişliği, DB yükü bağlantı sayısından bağımsız |
| D-040 | 2026-12-02 | faz-2/05 | Canlı akış gecikmesi kapıda NOTIFY→istemci olarak ölçülür (API payı, hedef p95 ≤ 2 sn); uçtan uca (okuma→istemci) bilgi amaçlı raporlanır (yazıcı 2 sn flush dahil ~3 sn); /ws kimliksiz bağlantıyı önce kabul edip 4401 ile kapatır | Tarayıcı kapanış kodunu görebilsin; ölçüm APInin kontrolündeki kısmı ayırır |
| D-041 | 2026-12-02 | faz-3/01 | Web API'yi `/api` önekiyle çağırır, vekil (Vite dev/preview, üretimde ters vekil) öneki kırpar; API kökte kalır; canlı akış `/api/ws` | SPA yolları (/sites…) API yollarıyla çakışmasın; API ve betikler değişmez |
| D-042 | 2026-12-02 | faz-3/01 | Web yığını: React 19, Vite 8, TypeScript 7 (strict, noUncheckedIndexedAccess), Tailwind 4 (CSS değişkenli tokenlar, data-theme koyu/açık), TanStack Router (kod tabanlı) + Query, i18next tr varsayılan; durum renkleri Okabe-Ito + simge + metin; oturum httpOnly çerez, 401'de tek seferlik /auth/refresh | Renk körü dostu, tek kaynaktan tema, token JS'e açılmaz |
