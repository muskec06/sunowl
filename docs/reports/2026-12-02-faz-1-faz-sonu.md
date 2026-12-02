# SunOwl ilerleme raporu — 2026-12-02 — Faz 1 faz sonu

## Özet
Faz 1 (Toplayıcı) tamamlandı. 10×35 sim filosunda 60× hızlandırılmış 24 saatlik gün boyunca hızlı tur
en fazla 4,53 sn, veri kaybı 0, günlük enerji DB ile sim truth arasında en fazla %0,014 fark. Ara rapordan bu
yana haberleşme sağlığı, `sunowl bench` ve performans temeli eklendi; yazıcıda bir yarış durumu bulunup düzeltildi.

## Tamamlanan adımlar (bu rapor dönemi)
| Adım | Commit | Bir cümle |
| --- | --- | --- |
| 05-haberlesme-sagligi | df8d601 | p50/p95, hata oranı, gateway_health, comm olayları, `collect status` |
| 06-faz1-kapisi | 8a5e60f | 24 saatlik kapı geçti; `sunowl bench` ve evals/bench_baseline.json |

## Ölçümler
| Metrik | Değer | Önceki | Hedef |
| --- | --- | --- | --- |
| Test sayısı / durum | 116 hızlı + 3 slow / yeşil | 109 / yeşil | yeşil |
| Hızlı tur p50 / maks (24 sa kapı) | 4,47 / 4,53 sn | 4,4 sn | ≤ 15 sn |
| Veri kaybı (61 260 satır) | 0 | 0 | 0 |
| Günlük enerji hatası (maks, 350 cihaz) | %0,014 | - | ≤ %0,5 |
| Yazma hızı (temel) | 40,9 satır/sn | - | - |

## Yeni kararlar
- D-035: cihaz online/offline durumunun tek kaynağı worker sağlığı
- D-036: `sunowl bench` ve temel kıyası (%20 tolerans, kayıp > 0 = gerileme)

## Riskler ve açık konular
- Kısa süre (≈1 dk) main kırmızı kaldı (commit zincirinde çıkış kodu kaçtı) → commit betiği artık önce check.sh çalıştırıyor
- Timescale yolu hâlâ doğrulanmadı → Faz 9 Docker imajında Timescale ile bench
- 40 satır/sn gerçek yükün çok üstünde; ölçek sorunu beklenmiyor

## Sıradaki
- Faz 2: 01 API iskeleti, 02 kimlik/roller, 03 okuma uçları, 04 canlı akış, 05 kapı
- Kullanıcıdan beklenen: yok
