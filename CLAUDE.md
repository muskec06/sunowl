# SunOwl — Claude Code kuralları

SunOwl, GES (güneş santrali) filolarını izleyen ve kontrol eden çok markalı bir
SCADA/izleme platformu. İlk kullanıcı: 10 saha (GES01–GES10) × 35 ABB TRIO-20/27.6
inverter, her saha bir Modbus TCP→RTU gateway arkasında. Hedef: ürünleştirip satmak.
Ayrıntı: docs/PROJECT.md (baştan sona okunmaz, bkz. aşağı).

## Saha güvenliği (en önemli kural)
- Geliştirme ve testler YALNIZCA simülatöre (sunowl-sim) bağlanır.
- Gerçek gateway IP'leri yalnızca data/ altındaki yerel config'te durur; repoya girmez.
- Gerçek cihaza YAZMA (güç kısıtlama, remote on/off, alarm reset) yalnızca Faz 10'da,
  kullanıcının o oturumda açıkça onay verdiği adımda yapılır. Okuma da Faz 10'a kadar yok.
- Her yazma komutu komut tablosundan geçer (audit log) ve sonrasında geri okunarak
  doğrulanır. Koddan doğrudan "write_register" çağrısı yalnızca sürücü katmanında olur.

## Temel kurallar
- Bir RS-485 hattında aynı anda tek istek: her gateway için tek bağlantı + tek kuyruk.
  Saha içinde paralellik yok, sahalar arası paralel.
- Cihaz bilgisi koda gömülmez: register haritaları sunowl/drivers/profiles/*.yaml'da.
  Yeni marka = yeni profil (+ gerekirse küçük bir codec), çekirdeğe dokunmadan.
- Ölçü birimleri içeride SI (W, V, A, Hz, °C, Wh). Ölçek/word order profilde çözülür.
- Zaman damgaları UTC ve timezone-aware; arayüzde Europe/Istanbul.
- Her kayıtta org_id (çok kiracılı ürün). Saha → gateway → cihaz hiyerarşisi.
- Varsayılan kısıtlama modu "dynamic + keepalive": yazılım durursa inverter timeout
  sonunda %100'e döner (D-007). Siteye göre değiştirilebilir.
- data/ commit edilmez. Gizli bilgiler (.env, EPİAŞ şifresi) repoya girmez.

## Araçlar
- Python 3.12, uv, tek paket `sunowl/` + alt paketler (D-019), ruff, pytest, pydantic v2,
  pymodbus 3.x (async); pyright strict: sunowl/drivers, collector, control (D-015)
- PostgreSQL 16 (+ TimescaleDB isteğe bağlı, D-018), SQLAlchemy 2 (async) + Alembic, FastAPI
- Web: React + TypeScript + Vite, TanStack Query, ECharts, Tailwind (apps/web, pnpm); PWA (D-016)
- Dağıtım: Docker Compose (tek sunucu)

## Komutlar (Faz 0'da kurulur)
- bash scripts/setup.sh   (konteyner geçici: HER oturumun başında; uv sync + yerel PostgreSQL)
- uv run sunowl sim --sites 10 --inverters 35        (simülatör filosu)
- uv run sunowl collect --config data/fleet.yaml      (toplayıcı)
- uv run sunowl api                                   (FastAPI)
- uv run pytest -q -m "not slow" ; uv run ruff check --quiet ; uv run pyright
- uv run pytest -q -m slow   (yalnız ilgili adımda ve faz kapısında)
- uv run sunowl bench        (performans kabulü; temel: evals/bench_baseline.json, D-021)
- python3 scripts/progress.py   (ilerleme özeti; rapor için ham veri)

## Oturum düzeni

### Okuma sırası (yalnızca bunlar)
1. docs/STATUS.md — sıradaki adım ve son devir notları
2. docs/DECISIONS.md — kalıcı kararlar
3. docs/steps/<faz>/<NN>-*.md — adımın tanımı
4. Devir notunda adı geçen kod dosyaları ve dokunacağın dosyalar
docs/PROJECT.md'yi baştan sona okuma; gerekirse grep ile ilgili bölümü oku.
Register ayrıntısı için docs/vendors/abb-trio-gt05.md (PDF'i açma). Tüm repoyu tarama.

### Tek adım
- Her oturum TEK adım yapar. Adım dosyasındaki "Kapsam dışı"na dokunma.
- Adım bir oturuma sığmayacak kadar büyükse adım dosyasını NNa/NNb diye böl,
  STATUS'a ekle, yalnızca NNa'yı yap.
- Belirsizlikte en makul seçimi yap, devir notuna yaz, devam et. Kalıcı
  etkisi olan seçimi DECISIONS.md'ye ekle.
- Ürün, maliyet veya dış hizmet (hesap, ücretli API, lisans) kararı gereken yerde dur ve sor.

### Token disiplini
- Dosyaları hedefli oku (grep, satır aralığı); aynı dosyayı tekrar okuma.
- `pytest -q`, `ruff check --quiet`; uzun log'ları dosyaya yaz, yalnızca son
  satırlarına veya hatalara bak (runbrief varsa onunla çalıştır).
- Büyük dosyaları (veri dökümleri, lock dosyaları, PDF, build çıktısı) okuma;
  sayım/özet çıkaran kısa komut kullan.
- Web build/test çıktısını da dosyaya yaz; yalnızca hataları oku.
- Kullanıcıya son mesaj en fazla 10 satır: ne yapıldı, test durumu, commit
  hash'i, sıradaki adım. Kod veya dosya içeriği tekrar etme.

### main her zaman yeşil
- main'e yalnızca testler ve ruff (web adımlarında tsc + vitest) temizken push edilir. PR açılmaz.
- Adım bitince: test + lint → commit → `git push origin main`.

### Yarım kalan adım
Bağlam dolmak üzereyse veya çözülemeyen bir sorun varsa durmadan önce:
- Testler yeşilse: commit + push main; adımı STATUS'ta "yarım" yap.
- Testler kırmızıysa: `wip/<adım-adı>` branch'ine commit + push; main'de
  yalnızca STATUS'u güncelle ("yarım, kod wip/<adım-adı>'nda").
- Her iki durumda devir notuna "Kalan" listesini yaz.

### Devir notu (her adım sonunda, STATUS.md'ye, en fazla 8 satır)
```
### <adım-adı> — tamam|yarım (<commit-hash>)
- Ne var: <dosya/modül> (<önemli fonksiyon/sınıf>), ...
- Sonraki adımın kullanacağı: <arayüz/imza>
- Çalıştır: <tek komut>
- Karar: <varsa; kalıcıysa DECISIONS.md'ye de>
- Açık/sorun: <varsa>
- Kalan: <yalnızca yarım adımda>
```

### STATUS.md bakımı (büyümeyi sınırla)
- STATUS.md'de yalnızca mevcut fazın tablosu, SON 3 devir notu ve "Denenip alınmayanlar"
  (en fazla 5 satır: işe yaramayan yaklaşım + neden; aynı şeyi yeniden denememek için) durur.
- Eski devir notları docs/history/<faz>.md'ye taşınır; faz bitince tablosu da.

### DECISIONS.md
- Her karar tek satır: `D-NNN | tarih | adım | karar | gerekçe (kısa)`.
- Karar değişirse eski satır silinmez; "→ D-MMM ile değişti" eklenir.
- 60 satırı geçerse değişmiş kararları docs/history/decisions-archive.md'ye taşı.

### Raporlama
- Her faz sonunda (zorunlu), her 4 tamamlanan adımda bir veya kullanıcı "rapor" isterse.
- docs/reports/YYYY-MM-DD-<faz>-<ara|faz-sonu>.md, en fazla 40 satır, Türkçe,
  docs/reports/TEMPLATE.md formatında. Ham veri: `python3 scripts/progress.py`.
- Rapor ayrı oturum değildir; tetiklendiği adımın sonunda aynı push'a girer.

### Dil
- Kod yorumları ve commit mesajları İngilizce; arayüz metinleri Türkçe (i18n ile
  İngilizce de), STATUS, devir notları, kararlar ve raporlar Türkçe.

## Mevcut faz
Faz 10 — Pilot (gerçek sahalar). Gerçek cihaza okuma/yazma yalnız kullanıcının o oturumdaki açık onayıyla;
onay yoksa adıma başlama, sor.
