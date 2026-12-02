# 04b — Raporların e-postayla otomatik gönderimi

**Amaç:** Günlük/aylık raporun alıcılara kendiliğinden gitmesi.

**Yapılacaklar**
- Org ayarında alıcılar ve saat; `sunowl reports --watch`: dün için günlük, ayın 1'inde geçen ay için aylık rapor; ekli PDF/Excel.
- Tekrar göndermeme (gönderim kaydı), hata durumunda yeniden deneme; SMTP bilgileri .env'de (D-057).

**Bitti sayılır:** Sahte SMTP ile testler; push.

**Kapsam dışı:** Gerçek SMTP hesabı (kullanıcı, ertelendi); özel rapor tasarımcısı.
