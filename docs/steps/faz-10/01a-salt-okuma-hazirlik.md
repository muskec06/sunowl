# 01a — Salt okuma hazırlığı (simülatörde)

**Amaç:** Sahaya çıkmadan önce gereken salt okuma araçları; gerçek cihaza dokunmaz.

**Yapılacaklar**
- `collect --read-only`: komut yürütücü/keepalive kapalı, tüm gateway'ler çalışma anında yazmaya kilitli.
- `sunowl probe --site`: birkaç tur okuma; değer makullüğü (word order/ölçek/adres), slave adresi eşleşmesi,
  sayaç geri gitmesi, gecikme p50/p95, önerilen tur periyotları; Markdown rapor (IP yazmaz).
- Pilot fleet şablonu (`examples/fleet.pilot-ges01.example.yaml`), runbook (`docs/pilot/ges01-runbook.md`).

**Bitti sayılır:** Sim testleri (yanlış word order ve yanıtsız cihaz yakalanır) yeşil; push.

**Kapsam dışı:** Gerçek gateway'e bağlantı (01b).
