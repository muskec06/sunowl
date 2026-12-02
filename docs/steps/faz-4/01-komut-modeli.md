# 01 — Komut modeli

**Amaç:** Komut tablosu ve durum makinesi.

**Yapılacaklar**
- Komut: tip (set_power, reset_power, remote_on, remote_off, reset_alarms), hedef (cihaz listesi / saha / tag), parametreler, mod (dynamic/permanent), isteyen, onaylayan, durum geçmişi.
- Durumlar: requested → approved → queued → sent → verified | partial | failed | expired; geçişler audit_log'a.
- Onay kuralları config'ten: saha geneli ve remote_off ikinci kişi (admin) onayı.

**Bitti sayılır:** Durum makinesi testleri yeşil; push.

**Kapsam dışı:** Cihaza gönderim.
