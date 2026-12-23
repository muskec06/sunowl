# Diğer markalar — gereken bilgi listesi

ABB TRIO, Entes, IMT ışınım sensörü, Huawei, Sungrow, Solis, Growatt, GoodWe (G3) ve Janitza profilleri üreticinin kendi belgesinden yazıldı. SunSpec profili standarttan yazıldı.
Hiçbiri henüz gerçek cihazda denenmedi. Aşağıdakiler geldikçe profil belgeyle karşılaştırılır ve düzeltilir.

## Her marka için istenen
1. **Tam model ve firmware sürümü** (etiket fotoğrafı yeterli; seri numarasını kapatın).
2. **Resmî Modbus register belgesi (PDF)**: üreticiden veya distribütörden, modele ve firmware'e uygun sürüm.
3. **Alarm/arıza kod listesi** (çoğu zaman aynı belgenin ekidir).
4. **Bağlantı:** doğrudan RS-485 + gateway mi, üreticinin logger'ı mı (model); logger'ı aynı anda okuyan başka yazılım var mı.
5. **Yalnız izleme mi, kısıtlama da mı** isteniyor.

IP adresi, şifre ve seri numarası sohbete veya repoya yazılmaz; IP'ler yalnız sunucudaki `data/` altında durur.
Repo herkese açıkken üretici PDF'i de eklenmez (dağıtım izni belirsiz); sohbete yüklemek yeterli.

## Marka bazında eksik

| Öncelik | Profil | Bugünkü durum | Özellikle gereken |
| --- | --- | --- | --- |
| 1 | Entes MPR-3xS/4xS, MPR-60S/63 | Resmî tabloyla yazıldı (ek/18); cihazda denenmedi | Sahadaki tam model, akım/gerilim trafo oranları, akım yönü |
| 1 | Işınım sensörü | IMT Si-RS485…-MB resmî belgesiyle yazıldı (ek/18); cihazda denenmedi | Sensörün markası ve modeli; IMT değilse kılavuzu |
| 2 | Huawei SUN2000 | Resmî belgeyle karşılaştırıldı (ek/19); cihazda denenmedi | Tam model; SDongle mı SmartLogger mı; iletişim kesilince güvenli mod ayarı |
| 2 | Sungrow SG CX | Resmî belgeyle karşılaştırıldı (ek/19); cihazda denenmedi | Tam model (CX mi CX-P2 mi); WiNet-S mi Logger mı |
| 2 | Solis | Resmî belgeyle yeniden yazıldı (ek/20); cihazda denenmedi | Tam model (50 kW altı ayrı profil ister) |
| 2 | Growatt MAX / MID | Resmî belgeyle karşılaştırıldı (ek/20); cihazda denenmedi | Tam model; TL-X / TL3-XH ise ayrı profil gerekir |
| 2 | GoodWe DT / SDT | G3 belgesiyle karşılaştırıldı (ek/21); yalnız izleme, belgenin yazma adresleri çelişkili | Tam model ve doğru yazma adresi; MT / SMT / SDT G2 ise o serinin belgesi |
| 3 | Janitza UMG | Resmî adres listeleriyle karşılaştırıldı (ek/22); cihazda denenmedi | Tam model (604-PRO / 96RM ailesi dışındaysa belgesi), akım trafosu yönü |
| 3 | SunSpec uyumlu | Standarttan | Cihazın desteklediği model listesi (özellikle 123 / 704) |
| — | Listede olmayan marka | Profil yok | Yukarıdaki 5 madde; yeni marka = yeni profil dosyası |

## Bilgi geldikten sonra
1. Profil belgeyle satır satır karşılaştırılır, simülatör ve testler güncellenir (sahaya dokunmadan).
2. İlk gerçek cihazda `sunowl probe` ile yalnız okuma: model, sıralama, ölçek ve gecikme raporu (kullanıcı onayıyla).
3. Kısıtlama ancak ondan sonra, tek cihazda ve ayrı onayla denenir.
