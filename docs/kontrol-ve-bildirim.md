# Veri toplama süresi, Low/High power ve Telegram

Güncelleme: 2026-12-03. Ölçümler simülatörde yapıldı; gerçek hat süreleri Faz 10'da doğrulanacak.

## 1. Bir sahada 10 gateway: paralel veri toplama ne kadar sürer?

Kural: Bir RS-485 hattında aynı anda yalnızca tek istek olabilir (D-006). Her gateway kendi hattını sürer; bu yüzden
toplayıcı her gateway için ayrı bir worker çalıştırır (tek TCP bağlantısı + tek kuyruk). **10 gateway birbirini
beklemez, paralel okunur.** Toplam süre, en yavaş hattın tur süresine eşittir.

```
            ┌─ worker GW1 ─ TCP ─ Gateway 1 ─ RS-485 ─ 35 inverter ─┐
collector ──┼─ worker GW2 ─ TCP ─ Gateway 2 ─ RS-485 ─ 35 inverter ─┼─ hepsi aynı anda
            ┆         …                                             ┆
            └─ worker GW10 ─ TCP ─ Gateway 10 ─ RS-485 ─ 35 inverter┘
   Tur süresi ≈ max(gateway turu)   —   gateway turu ≈ cihaz sayısı × istek/cihaz × istek süresi
```

ABB TRIO hızlı grup (10 sn'de bir): Cihaz başına 2 istek; durum (124–131, 8 register) ve AC (132–151, 20 register).

**Ölçüm (simülatör, 1 saha × 10 gateway × 35 inverter = 350 inverter):**

| İstek başına hat gecikmesi | Gateway başına tur (70 istek) | 350 inverterin tamamı | Hata |
| --- | --- | --- | --- |
| 40 ms (19200 baud civarı) | 4,4 sn | **4,4 sn** (10 gateway paralel) | %0 |
| 100 ms (9600 baud, yavaş inverter) | 8,7 sn | **8,7 sn** | %0 |

Tek gateway'den okunsaydı aynı 350 inverter 10 kat sürerdi (40 ms'de ≈ 44 sn).

**Gerçek hat için kaba hesap (9600 baud, 8N1 ≈ 1,04 ms/bayt):**
- Durum isteği: 8 bayt istek + 21 bayt yanıt ≈ 30 ms, artı inverter yanıt süresi (~30 ms) ve 20 ms istek arası
  ≈ 90 ms.
- AC isteği: 8 + 45 bayt ≈ 55 ms + 50 ms ≈ 110 ms.
- Cihaz başına ≈ 0,2 sn; 35 inverter ≈ **7 sn**.
- Dakikada bir yavaş grup (DC, 22 register) eklenir; o turda süre ≈ 11 sn olur. Bu tur 10 sn'lik periyodu aşar ve
  bir hızlı tur atlanır (D-031, veri kaybı değil).
- 19200 baud'da tur ≈ 4 sn.

**Öneriler:**
- Gateway'leri 19200 baud'a ayarlayın (inverter destekliyorsa).
- Bir hatta 35'ten fazla cihaz bağlamayın.
- Pilotta gerçek tur süresi Sistem ekranında (gateway p95) izlenecek.

## 2. Low / Medium / High power ayarı nasıl yapılır?

Arayüzde **Kontrol** ekranı:
1. Hedef seçilir: saha, string etiketi veya tek tek inverterler.
2. Ön ayar seçilir: **Yüksek %100 · Orta %60 · Düşük %30** (D-052). İstenirse serbest bir yüzde girilir.
3. Mod seçilir. Varsayılan sahanın modudur, yani **dynamic + keepalive** (D-007).
4. Onay penceresi ("Komutu onayla") etkilenen cihaz sayısını, nominal gücü ve hedef kW'ı gösterir; onaylanınca komut oluşur.
5. Org politikası gerektiriyorsa ikinci bir yetkili komutu onaylar (dört göz). Her adım denetim kaydına girer.

Aynı ayarı otomatik yapmanın iki yolu var: **Plan** ekranındaki zaman kuralları ve PTF fiyat kuralları
(`sunowl schedule`). Ör. "PTF ≤ 0 → Düşük %0–30".

| Mod | Ne olur | Yazılım durursa |
| --- | --- | --- |
| dynamic (varsayılan) | Sınır geçicidir; keepalive sınırı 60 sn'de bir yeniden yazar | İnverter zaman aşımında (504, vars. 2 dk) kendiliğinden **%100'e döner** |
| permanent | Sınır inverter belleğine yazılır | **Sınır kalır.** Yalnız bilerek kullanılmalı |

"High power" (%100) iki şekilde yapılır: `reset_power` komutu ya da %100 sınırı. Bu komutlar her zaman serbesttir;
lisans salt okuma modunda bile çalışır (D-085).

## 3. ABB TRIO için Low power / High power isteği (şema)

ABB TRIO yeni API register'ları (D-009, docs/vendors/abb-trio-gt05.md):

| Register | Anlamı |
| --- | --- |
| 501 | Birim; 1 = % |
| 502 | Mod; 0 = dynamic, 1 = permanent |
| 508 | Dynamic aktif güç % |
| 512 | Permanent aktif güç % |
| 515 | Aktif güç reset → %100 |
| 503 | Rampa; vars. 15 × 4 sn = 60 sn |
| 504 | Dynamic zaman aşımı (dk) |

### Low power (%30, dynamic) — bir sahanın 35 inverteri

```
Operatör (Web)         API              Veritabanı                 Collector (runner + executor)       Gateway ─RS-485─ ABB TRIO ×35
     │ Kontrol: Düşük %30 │                  │                                  │                              │
     │──POST /commands───▶│ rol + lisans      │                                  │                              │
     │   preview → onay   │──INSERT command──▶│ requested                        │                              │
     │                    │                  │ (politika) approved ──NOTIFY─────▶│ FOR UPDATE SKIP LOCKED        │
     │                    │                  │◀──────────────── queued / sent ──│                              │
     │                    │                  │                                  │ profil planı (abb_trio_gt05)  │
     │                    │                  │                                  │ gateway kuyruğu: KOMUT önceliği
     │                    │                  │                                  │──FC06 slave 0 (broadcast*)──▶│ 501 = 1  (birim %)
     │                    │                  │                                  │──FC06 slave 0───────────────▶│ 502 = 0  (dynamic)
     │                    │                  │                                  │──FC06 slave 0───────────────▶│ 508 = 30 (%30)
     │                    │                  │                                  │──FC03 her slave 11…75───────▶│ geri oku 502, 508
     │                    │                  │◀── verified (35/35) + audit ─────│◀─────────── 0, 30 ───────────│
     │◀── canlı akış: güç rampa ile düşer ───│ active_curtailments (35 satır)   │                              │ rampa 60 sn'de %30'a iner
     │                    │                  │                                  │                              │
     │                    │                  │            KEEPALIVE: her 60 sn  │──FC06 508 = 30──────────────▶│ zaman aşımı sayacı sıfırlanır
     │                    │                  │                                  │                              │
     │                    │      (yazılım/iletişim durursa: 504 süresi dolunca inverter kendiliğinden %100'e döner)
```

\* Broadcast (slave 0) yalnızca hattaki bütün etkin cihazlar aynı profildeyse (tek marka) ve hepsi hedefteyse
kullanılır (D-079). Aksi hâlde aynı yazmalar slave slave sırayla gönderilir. Her durumda sonuç cihaz başına geri
okunarak doğrulanır.

### High power (%100'e dönüş)

```
Operatör: Yüksek %100 ──▶ komut reset_power (onay gerekmez, lisans kısıtı yok)
Collector ──FC06──▶ 515 = 1           (aktif güç reset)
          ──FC03──▶ geri oku 512 = 100 → verified
          active_curtailments satırı silinir, keepalive bu cihaz için durur
İnverter: rampa ile (503: ~60 sn) %100'e çıkar
```

Eski API (210/212/215) yalnızca profilde açıkça seçilirse kullanılır; yeni ve eski API asla birlikte yazılmaz.

Simülatörde ölçülen süreler (Faz 8 kapısı):
- Saha geneli %40 dinamik komut (24 hedef cihaz): 37 sn.
- Sıfırlama sonrası %100'e dönüş, ABB rampası dahil: 36 sn.

## 4. Telegram botu ne zaman, nasıl kullanılır?

**Botun işi yalnızca bildirim göndermek.** Telegram'dan komut almıyor; kontrol yalnız web arayüzünden, onay ve
denetim kaydıyla yapılır. Bu bilinçli bir güvenlik seçimi.

| Durum | Ne gönderilir | Örnek |
| --- | --- | --- |
| Alarm açıldı | Önem, saha, mesaj, saat, kod | `■ Kritik · GES03` / `INV 3/14 arıza: Şebeke kaybı` / `03.12 14:05 · E021` |
| Alarm tekrar açıldı | Tekrar sayısıyla | `▲ Uyarı · GES05 (tekrar, 3. kez)` |
| Alarm kapandı | Kural `on_clear` açıksa | `✓ Kapandı · Kritik · GES03` |
| Günlük özet | Her sabah 08:00 (yerel) | Açık alarmlar ve günün özeti |
| Eskalasyon | Alarm X dk açık ve onaylanmamışsa, yalnız eskalasyon kuralına | `⏫ Eskalasyon · Kritik · GES03 · 30 dk onaylanmadı` |
| Gateway koptu / cihaz offline | Haberleşme alarmı olarak | `■ Kritik · GES07` / `GES07-GW1 bağlantı yok` |

**Kurallar** (web: Bildirim kuralları, yalnız yönetici; ya da data/fleet.yaml → `notify.rules`. Her kural bir alıcı
grubudur. Ekrandan bir kez kaydedilince `fleet.yaml`'daki `notify` bölümü artık kullanılmaz, D-103):
- `channel: telegram`, `to: [chat_id…]` (grup veya kişi).
- `min_severity`: info / warning / critical (vars. warning).
- `sites`: yalnızca belirli sahalar (boş = hepsi). Ör. saha bekçisine yalnız kendi sahası.
- `hours`: kuralın etkin olduğu saat aralığı (ör. vardiya).
- `escalate_after_min`: kuralı **eskalasyon** kuralı yapar (ör. 30): alarm bu kadar dakika açık kalıp Alarm
  merkezinde onaylanmazsa bu alıcılara bir kez gider; bu kural başka mesaj almaz. Onaylanan/kapanan alarm
  eskale olmaz; bakımda açılan alarm eskale olmaz; tekrar açılan alarmın süresi yeniden başlar. Sessiz saatler
  eskalasyonu durdurmaz. Birden fazla kademe için farklı sürelerle birden fazla kural yazılır (30 dk şef, 120 dk müdür).
- **Sessiz saatler** (vars. 22:00–07:00): Bu saatlerde yalnızca kritik alarmlar gönderilir.
- **Bakım / susturma** (Alarm merkezi → Bakım): Bakım penceresinde alarmlar kaydedilir ama gönderilmez; pencere
  bitince hâlâ açık alarmlar tek mesajla gelir (`Bakım bitti (GES03): hâlâ açık 2 alarm — Kritik 1, Uyarı 1`).
  Susturma yalnız tek alarm kodunu (ör. bilinen arızalı string) belirli süre bastırır.
- Gönderim başarısız olursa en fazla 5 kez yeniden denenir (outbox). Bot token'ı yalnızca `.env` dosyasında durur
  (`SUNOWL_TELEGRAM_BOT_TOKEN`).

Örnek kullanım:

| Kural | Alıcı | Ayar |
| --- | --- | --- |
| Operasyon ekibi grubu | Grup sohbeti | warning ve üstü, bütün sahalar, kapanış bildirimi açık |
| Yönetici | Kişisel sohbet | yalnız critical, günlük özet açık |
| Saha bekçisi GES03 | Kişisel sohbet | warning ve üstü, `sites: [GES03]`, 07:00–19:00 |
| Vardiya şefi (eskalasyon) | Kişisel sohbet | critical, `escalate_after_min: 30` |

**Durum:** Kod ve testler hazır; ekranda her kural için test mesajı gönderilebilir. Gerçek bot hesabı ve token henüz oluşturulmadı (ertelendi).

**Eksik:** Telegram mesajları şu an yalnızca Türkçe; arayüz ise Türkçe/İngilizce. Kural bazında dil seçimi
(`lang`) sonraki iş olarak listede.
