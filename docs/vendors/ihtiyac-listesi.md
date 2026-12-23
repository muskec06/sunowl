# Diğer markalar — gereken bilgi listesi

Yalnız ABB TRIO profili üreticinin kendi belgesinden yazıldı. Diğerleri simülatörde çalışıyor, ama register adresleri
gerçek cihazda ya da resmî belgede karşılaştırılmadı. Aşağıdakiler geldikçe profil belgeyle karşılaştırılır ve düzeltilir.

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
| 1 | Entes MPR-45S / MPR-63 | Adresler tahmin; **gerçek sahada kullanılmamalı** | Modbus tablosu, akım/gerilim trafo oranları, akım yönü |
| 1 | Işınım sensörü | Genel yerleşim (Si-RS485TC benzeri) | Sensörün markası, modeli ve kılavuzu; PR hesabı buna bağlı |
| 2 | Huawei SUN2000 | Kamuya açık tanımdan | Belge; SDongle mı SmartLogger mı; iletişim kesilince güvenli mod ayarı |
| 2 | Sungrow SG CX | Kamuya açık belgeden | Belge; modelin cihaz tip kodu (kimlik denetimi yok); WiNet-S mi Logger mı |
| 2 | Solis | Bir kısmı bellekten | Belge; kısıtlama register'larının (43052, 43070) modele göre teyidi |
| 2 | Growatt MAX / MID | V1.24, eski harita | Belge; TL-X / TL3-X ise ayrı profil gerekir |
| 2 | GoodWe DT / SMT / MT | Yalnız izleme | Belge; güç sınırı register'ı varsa kısıtlama eklenebilir |
| 3 | Janitza UMG | Kamuya açık adres listesinden | Tam model, akım trafosu yönü |
| 3 | SunSpec uyumlu | Standarttan | Cihazın desteklediği model listesi (özellikle 123 / 704) |
| — | Listede olmayan marka | Profil yok | Yukarıdaki 5 madde; yeni marka = yeni profil dosyası |

## Bilgi geldikten sonra
1. Profil belgeyle satır satır karşılaştırılır, simülatör ve testler güncellenir (sahaya dokunmadan).
2. İlk gerçek cihazda `sunowl probe` ile yalnız okuma: model, sıralama, ölçek ve gecikme raporu (kullanıcı onayıyla).
3. Kısıtlama ancak ondan sonra, tek cihazda ve ayrı onayla denenir.
