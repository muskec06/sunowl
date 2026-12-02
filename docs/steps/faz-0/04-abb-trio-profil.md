# 04 — ABB TRIO GT05 profili

**Amaç:** ABB TRIO'nun okuma ve kontrol haritası profil olarak.

**Yapılacaklar**
- profiles/abb_trio_gt05.yaml: docs/vendors/abb-trio-gt05.md'deki bloklar (124–131, 132–151, 152–173 hızlı/yavaş; 100–123 statik; 308–369 opsiyonel), global state/inverter state/DC-DC/alarm tabloları (PDF notları 6–9'un tamamı).
- Yetenekler: set_active_power (dynamic: 501=1, 502=0, 508=X; permanent: 501=1, 502=1, 512=X), reset_active_power (515=1), remote_on_off (180), reset_alarms (181), heartbeat (300). Eski API varyantı `legacy: true` seçeneğiyle (210/212/215).
- Kimlik doğrulama: 100=4370 ve 101=72 değilse cihaz 'uyumsuz'.
- Testler: örnek register dökümünden beklenen normalize değerler.

**Bitti sayılır:** Profil yükleniyor, örnek dökümden doğru değerler; push.

**Kapsam dışı:** Reaktif güç/PF kontrolü, diğer markalar.
