# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-10/01b-salt-okuma-ges01
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-23-faz-10-ara-6](reports/2026-12-23-faz-10-ara-6.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73), Faz 6 (f1cab3d), Faz 7 (250a39e), Faz 8 (e829502), Faz 9 (f7c1159)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | tamam |
| 6 | Kısıtlama otomasyonu | 6 | tamam (01b Faz 10 içinde) |
| 7 | Analitik ve rapor | 7 | tamam |
| 8 | Çok marka | 8 | tamam |
| 9 | Ürünleşme | 8 | tamam |
| 10 | Pilot (gerçek sahalar) | 6 (+25 ek) | aktif |

## Faz 10 — Pilot (gerçek sahalar)

**Gerçek cihaz: her okuma/yazma adımı kullanıcının o oturumdaki açık onayıyla başlar (CLAUDE.md "Saha güvenliği").**

| Adım | Durum | Commit |
| --- | --- | --- |
| [ek/02-yazma-kilidi](steps/ek/02-yazma-kilidi.md) | tamam | 4da8ae7 |
| [ek/03-bakim-modu](steps/ek/03-bakim-modu.md) | tamam | fb11b48 |
| [ek/04a1-reaktif-izleme](steps/ek/04a1-reaktif-izleme.md) | tamam | 4f89e65 |
| [ek/04a2-reaktif-arayuz](steps/ek/04a2-reaktif-arayuz.md) | tamam | cbadd93 |
| [01a-salt-okuma-hazirlik](steps/faz-10/01a-salt-okuma-hazirlik.md) | tamam | 558dbec |
| [ek/04b1-reaktif-kontrol-sim](steps/ek/04b1-reaktif-kontrol-sim.md) | tamam | f7ce31c |
| [ek/04b2-reaktif-kontrol-arayuz](steps/ek/04b2-reaktif-kontrol-arayuz.md) | tamam | 5ecaaf4 |
| [ek/05-alarm-eskalasyonu](steps/ek/05-alarm-eskalasyonu.md) | tamam | e062fa3 |
| [ek/06-epias-canli](steps/ek/06-epias-canli.md) | tamam | 1648553 |
| [ek/07-kontrol-yalitimi](steps/ek/07-kontrol-yalitimi.md) | tamam | 29f3347 |
| [ek/08-arayuz-guven](steps/ek/08-arayuz-guven.md) (kullanıcı isteği) | tamam | cdb5d19 |
| [ek/09-arayuz-tamamlama](steps/ek/09-arayuz-tamamlama.md) (kullanıcı isteği) | tamam | 78fddbd |
| [ek/10-etiket-sahasi](steps/ek/10-etiket-sahasi.md) (kullanıcı isteği) | tamam | 49cfca9 |
| [ek/11-arayuz-cila](steps/ek/11-arayuz-cila.md) (kullanıcı isteği) | tamam | 79460bf |
| [ek/12-giris-guvenligi](steps/ek/12-giris-guvenligi.md) (kullanıcı isteği) | tamam | e11cea5 |
| [ek/13-kullanici-ekrani](steps/ek/13-kullanici-ekrani.md) (kullanıcı isteği) | tamam | 870761b |
| [ek/14-tatil-gunleri](steps/ek/14-tatil-gunleri.md) (kullanıcı isteği) | tamam | 3aefaa0 |
| [ek/15-bildirim-kurallari](steps/ek/15-bildirim-kurallari.md) (kullanıcı isteği) | tamam | d575229 |
| [ek/16-pr-sutunu](steps/ek/16-pr-sutunu.md) (kullanıcı isteği) | tamam | fe3e085 |
| [ek/17-kurulum-testi-belgeler](steps/ek/17-kurulum-testi-belgeler.md) (kullanıcı isteği) | tamam | dd1f1e7 |
| [ek/18-entes-isinim](steps/ek/18-entes-isinim.md) (kullanıcı isteği) | tamam | 5ca7f19 |
| [ek/19-huawei-sungrow](steps/ek/19-huawei-sungrow.md) (kullanıcı isteği) | tamam | 9f1a70e |
| [ek/20-solis-growatt-goodwe](steps/ek/20-solis-growatt-goodwe.md) (kullanıcı isteği) | tamam | 04f28dd |
| [ek/21-goodwe-belge](steps/ek/21-goodwe-belge.md) (kullanıcı isteği) | tamam | 6f2d0b7 |
| [ek/22-janitza-belge](steps/ek/22-janitza-belge.md) (kullanıcı isteği) | bekliyor | |
| [01b-salt-okuma-ges01](steps/faz-10/01b-salt-okuma-ges01.md) | bekliyor | |
| [02-tum-sahalar-okuma](steps/faz-10/02-tum-sahalar-okuma.md) | bekliyor | |
| [03-tek-inverter-kontrol](steps/faz-10/03-tek-inverter-kontrol.md) | bekliyor | |
| [ek/04b3-reaktif-kontrol-saha](steps/ek/04b3-reaktif-kontrol-saha.md) | bekliyor | |
| [04-saha-kontrol](steps/faz-10/04-saha-kontrol.md) | bekliyor | |
| [05-otomatik-plan](steps/faz-10/05-otomatik-plan.md) | bekliyor | |
| [faz-6/01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | tamam | 78ecf4b |
| [ek/01-marka-arayuz](steps/ek/01-marka-arayuz.md) (kullanıcı isteği) | tamam | 8ba493f |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

- Inter web fontu (@fontsource): mobil Lighthouse 93→79 (sınır 80) → sistem yazı tipi yığını (D-087)
- Performansı tüm saha için tek akran eşiğiyle ölçmek (D-067): DC/AC tasarım farkı ±%9, sağlam inverterler işaretlendi → kendi tabanı (D-071)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### ek/21-goodwe-belge — tamam (6f2d0b7)
- Ne var: goodwe_dt.yaml (32 arıza biti, durumlar, 40480 güç sınırı yalnız okunur); `Alarms.active_bits` artık (nokta, kod) döner
- Düzelen hata: profildeki `fc: 16` tek register'da yok sayılıyordu, hep FC06 gidiyordu
- Çalıştır: uv run pytest -q tests/test_vendor_docs.py tests/test_vendor_misc.py
- Karar: D-109
- Açık/sorun: belgenin yazma örnekleri tablodan 1000 fazla (41327/40327), kontrol bu yüzden kapalı; belge başlığı tek faz G3; MT/SMT/SDT G2 haritası doğrulanmadı, cihazda denenmedi

### ek/20-solis-growatt-goodwe — tamam (04f28dd)
- Ne var: solis_3p.yaml (yeniden), growatt_max.yaml (genişledi), goodwe_dt.yaml (enerji adresleri); profilde `min_interval_ms`, `raw_map`, `if_differs`, `alarms.warning_point`
- Düzelen hata: Solis hibrit haritasını kullanıyordu (hiçbir değer okunmazdı); GoodWe günlük/toplam enerji yanlış adresteydi; Growatt uyarı kodu yanlış adresteydi, 255 = sınırsız "%255" görünürdü
- Çalıştır: uv run pytest -q tests/test_vendor_docs.py tests/test_vendor_misc.py
- Karar: D-108 (D-076'yı değiştirir)
- Açık/sorun: GoodWe üretici belgesi indirilemedi; Growatt arıza numaraları ve sınırın açılışta kalkması pilotta doğrulanacak

### ek/19-huawei-sungrow — tamam (9f1a70e)
- Ne var: huawei_sun2000.yaml, sungrow_sg_cx.yaml belgeyle aynı; profilde kod aralığı, `alarms.valid_states` (codec), `alarms.bits` (alarm motoru)
- Düzelen hata: Sungrow MPPT9 adresi yanlıştı, olmayan girişler 6553 V / 655 A okunurdu, eski arıza kodu alarm kalırdı; Huawei uyarı bitleri alarm üretmiyordu, iki okuma bloğu tanımsız adres içeriyordu
- Çalıştır: uv run pytest -q tests/test_vendor_docs.py
- Karar: D-107
- Açık/sorun: gerçek cihazda denenmedi; Huawei 42019 geri dönüş süresi pilotta denenecek (D-007 için önemli)
