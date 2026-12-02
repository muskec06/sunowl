# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-7/01-enerji
**Rapor sayacı:** 0/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-6-ara](reports/2026-12-02-faz-6-ara.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2), Faz 3 (c7a1ae9), Faz 4 (c6d9ae9), Faz 5 (03e7e73)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | tamam |
| 4 | Güvenli kontrol | 7 | tamam |
| 5 | Alarm ve bildirim | 4 | tamam |
| 6 | Kısıtlama otomasyonu | 6 | aktif |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 6 — Kısıtlama otomasyonu

| Adım | Durum | Commit |
| --- | --- | --- |
| [01a-fiyat-altyapisi](steps/faz-6/01a-fiyat-altyapisi.md) | tamam | 2be5141 |
| [01b-epias-ptf](steps/faz-6/01b-epias-ptf.md) | ertelendi (EPİAŞ hesabı) | |
| [02-zaman-plani](steps/faz-6/02-zaman-plani.md) | tamam | a9387d7 |
| [03a-fiyat-kurallari](steps/faz-6/03a-fiyat-kurallari.md) | tamam | da4fc9a |
| [03b-scheduler](steps/faz-6/03b-scheduler.md) | tamam | b290706 |
| [04-plan-ekrani](steps/faz-6/04-plan-ekrani.md) | tamam | 6f0a5a1 |
| [05-kuru-calistirma](steps/faz-6/05-kuru-calistirma.md) | tamam | 06b23b9 |
| [06a-plan-dogrulama](steps/faz-6/06a-plan-dogrulama.md) | tamam | 3fd029d |
| [06b-faz6-kapisi](steps/faz-6/06b-faz6-kapisi.md) | tamam | f1cab3d |

Durum değerleri: bekliyor · yarım · tamam · atlandı · ertelendi

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### 06b-faz6-kapisi — tamam (f1cab3d)
- Ne var: scripts/gate_faz6.py (canlı sim, 3 saha × 35, GES01/02 otomatik, GES03 kontrol, 24 s @60×), evals/faz6_gate.json; control/runner.py enjekte saat düzeltmesi
- Sonuç: 75 600 örnek, yanlış 0 (35 tolerans içi), GES03 sapma 0; 9 komut hepsi verified; scheduler durunca 70 kısıtlı inverter 14 dk'da %100 (bütçe 25), 70 kiralama lapsed
- Sonraki adımın kullanacağı: Faz 7 — ölçüm tabloları, dryrun.measured_profile
- Çalıştır: uv run python scripts/gate_faz6.py --json evals/faz6_gate.json (~25 dk)
- Karar: D-065
- Açık/sorun: 01b-epias-ptf ertelendi (EPİAŞ hesabı); kapı sentetik fiyatla

### 06a-plan-dogrulama — tamam (3fd029d)
- Ne var: scripts/gate_faz6_plan.py (bağımsız referans: ref_schedule_active, ref_price_tiers, reference), evals/faz6_ptf_7d.json (7 gün sentetik sim PTF, EPİAŞ değil), evals/faz6_gate_plan.json
- Sonuç: 350 cihaz × 672 dilim = 235 200 karşılaştırma, fark 0; 54 040 dilim kısıtlı (%0: 19 950, %30: 19 180, %60: 10 430, %70: 4 480); 6 etkin kuralın hepsi en az bir dilimde kazanıyor; build_plan 0,09 sn
- Sonraki adımın kullanacağı: aynı kural seti (SCHEDULE, PRICE) canlı sim kapısında kullanılabilir
- Çalıştır: uv run python scripts/gate_faz6_plan.py --json evals/faz6_gate_plan.json
- Açık/sorun: gerçek EPİAŞ fiyatlarıyla tekrar (01b sonrası, --record yerine gerçek dosya)

### 05-kuru-calistirma — tamam (06b23b9)
- Ne var: sunowl/curtail/dryrun.py (evaluate, SiteImpact, DryRun, median_profile, measured_profile), GET /curtail/dryrun; web plan/DryRunPanel.tsx (useDryRun)
- Sonraki adımın kullanacağı: evaluate(fleet, plan, profile, prices, start, end); build_plan + price_windows (kapı: 7 günlük kayıtlı PTF ile elle hesap karşılaştırması)
- Çalıştır: uv run pytest -q tests/test_dryrun.py ; pnpm -C apps/web exec vitest run src/plan
- Karar: D-064
- Açık/sorun: beklenen profil saha ortalaması (cihaz farkları yok sayılır); ölçüm yoksa tahmin yok
