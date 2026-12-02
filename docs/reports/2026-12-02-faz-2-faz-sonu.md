# SunOwl ilerleme raporu — 2026-12-02 — Faz 2 faz sonu

## Özet
Faz 2 (API) kapandı. FastAPI üzerinde kimlik/roller, filo okuma uçları ve WebSocket canlı akış hazır;
kapı 350 cihazlık simülatör filosu üzerinde geçti: 71/71 yetki kontrolü, canlı akış p95 1,04 sn (hedef ≤ 2 sn).
Ara rapordan bu yana yalnız kapı adımı eklendi; yeni özellik yok.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 04-canli-akis | a1f169f | /ws snapshot + delta, 1 sn birleştirme (ara raporda) |
| 05-faz2-kapisi | 6cc03c2 | Uçlar × roller matrisi + 350 cihaz canlı akış gecikmesi |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Test sayısı / durum | 130 geçti, 1 atlandı | 129 | yeşil |
| Yetki matrisi (14 uç × 5 rol + /ws) | 71/71 | — | tamamı |
| Canlı akış NOTIFY→istemci p50/p95/maks | 1,03 / 1,04 / 1,04 sn | — | p95 ≤ 2 sn |
| Uçtan uca okuma→istemci p50/p95 | 2,10 / 2,96 sn | — | bilgi |
| Canlı akışta görülen cihaz | 350/350 (11 istemci, 7380 delta/60 sn) | — | 350 |

## Yeni kararlar
- D-039: /ws delta akışı, tek LISTEN bağlantısı, 1 sn birleştirme
- D-040: kapı gecikmesi NOTIFY→istemci; /ws kimliksizi 4401 ile kapatır

## Riskler ve açık konular
- Uçtan uca gecikme yazıcının 2 sn flush'ına bağlı → gerekirse canlı veri için flush kısaltılabilir (Faz 9 ayarı)
- Canlı hub her itişte yeni DB bağlantısı açıyor → yük testi Faz 9'da
- Uzak `wip/faz-2-api` dalı silinemedi (proxy silme isteğini reddediyor) → kullanıcı GitHub'dan silebilir
- JWT sırrı dağıtımda SUNOWL_JWT_SECRET ile verilmeli

## Sıradaki
- Faz 3: 01-web-iskelet, 02-filo-genel-bakis, 03-saha-ekrani, 04-inverter-ekrani
- Kullanıcıdan beklenen: yok
