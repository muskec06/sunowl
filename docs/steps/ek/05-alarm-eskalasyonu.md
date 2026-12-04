# ek/05 — Alarm eskalasyonu (kullanıcı seçimi; saha beklerken)

**Amaç:** Kritik alarm belirli süre onaylanmazsa bir üst kişiye/kanala haber vermek.

**Yapılacaklar**
- `notify.rules[].escalate_after_min`: kural yalnız bu süre açık + onaysız kalan alarmları alır; birden çok kademe.
- Notifier tick'inde `escalate` outbox satırları (açılış × süre başına bir kez, key ile); onay/kapanışta düşer;
  bakımda açılan alarm eskale olmaz; tekrar açılışta saat yeniden başlar; sessiz saatler uygulanmaz.
- Belgeler: kontrol-ve-bildirim.md.

**Bitti sayılır:** Testler yeşil; push.

**Kapsam dışı:** Telefon araması/SMS, nöbet çizelgesi.
