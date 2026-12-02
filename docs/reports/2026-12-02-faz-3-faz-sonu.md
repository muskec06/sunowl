# SunOwl ilerleme raporu — 2026-12-02 — Faz 3 faz sonu

## Özet
Faz 3 (web arayüzü) kapandı. Giriş, canlı filo genel bakış, saha ısı haritası, inverter ekranı ve
grafikler simülatör verisiyle uçtan uca çalışıyor. Kapı gerçek süreçlerle (sim, collect, api, vite preview)
koştu: duman testi hatasız, Lighthouse mobil 93 / masaüstü 100, ilk boya hedefin çok altında.
Ara rapordan sonra grafik sayfası eklendi ve grafik ekranları tembel yüklemeye alındı (mobil skor 79 → 93).

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 05-grafikler | 1a6a353 | Gün/hafta/ay/yıl, 8 inverter karşılaştırma, CSV, URL'de paylaşılabilir durum |
| 06-faz3-kapisi | c7a1ae9 | Playwright duman + Lighthouse + ekran görüntüleri; tembel yükleme, mobil menü |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Python / web testleri | 133 / 35 geçti | 133 / 29 | yeşil |
| Duman testi (giriş→filo→saha→inverter→grafik) | 6/6, konsol hatası 0 | — | hatasız |
| İlk boya (giriş / filo, yerel) | 88 / 52 ms | — | ≤ 2 sn |
| Lighthouse performans mobil / masaüstü | 93 / 100 | 79 (tembel yükleme öncesi) | ≥ 80 |
| Mobil simüle FCP / LCP | 1,52 / ~2,3 sn | 2,66 / 3,35 sn | FCP ≤ 2 sn |
| İlk JS paketi (gzip) | 133 kB (+ECharts 184 kB gerektiğinde) | ~300 kB | küçük |

## Yeni kararlar
- D-046: grafik durumu URL'de, takvim aralıkları İstanbul saatiyle, istemci tarafı CSV
- D-047: web kapısı gerçek süreçlerle; ECharts tembel yükleme; mobil üst menü

## Riskler ve açık konular
- vite preview sıkıştırmasız sunar; üretimde ters vekil gzip/brotli vermeli (Faz 9 dağıtım)
- ABB profilinde normalize güç limiti noktası yok → Faz 4/01'de eklenmeli (setpoint "gerçekleşen")
- Uzak `wip/faz-2-api` dalı silinemiyor (proxy) → kullanıcı GitHub'dan silebilir

## Sıradaki
- Faz 4: 01-komut-modeli, 02-yurutucu, 03-keepalive, 04-kontrol-api-ui (yalnız simülatöre yazma)
- Kullanıcıdan beklenen: yok
