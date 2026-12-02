# Durum

Her oturum aşağıdaki tabloda ilk "bekliyor" veya "yarım" adımı uygular.
Kurallar: CLAUDE.md → "Oturum düzeni". Faz bitince sonraki fazın tablosu buraya
docs/steps/<faz>/ dosya adlarından kurulur.

**Sıradaki adım:** faz-3/04-inverter-ekrani
**Rapor sayacı:** 3/4 tamamlanan adım (4'te ara rapor; faz sonunda faz raporu)
**Son rapor:** [2026-12-02-faz-2-faz-sonu](reports/2026-12-02-faz-2-faz-sonu.md)
**Tamamlanan fazlar:** Faz 0 (6b028fe), Faz 1 (8a5e60f), Faz 2 (6cc03c2)

## Fazlar

| Faz | Ad | Adım | Durum |
| --- | --- | --- | --- |
| 0 | Temel | 8 | tamam |
| 1 | Toplayıcı | 6 | tamam |
| 2 | API | 5 | tamam |
| 3 | Web arayüzü | 6 | aktif |
| 4 | Güvenli kontrol | 6 | bekliyor |
| 5 | Alarm ve bildirim | 4 | bekliyor |
| 6 | Kısıtlama otomasyonu | 6 | bekliyor |
| 7 | Analitik ve rapor | 5 | bekliyor |
| 8 | Çok marka | 6 | bekliyor |
| 9 | Ürünleşme | 6 | bekliyor |
| 10 | Pilot (gerçek sahalar) | 5 | bekliyor |

## Faz 3 — Web arayüzü

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-web-iskelet](steps/faz-3/01-web-iskelet.md) | tamam | 5907f8b |
| [02-filo-genel-bakis](steps/faz-3/02-filo-genel-bakis.md) | tamam | d7b2710 |
| [03-saha-ekrani](steps/faz-3/03-saha-ekrani.md) | tamam | bac568e |
| [04-inverter-ekrani](steps/faz-3/04-inverter-ekrani.md) | bekliyor | |
| [05-grafikler](steps/faz-3/05-grafikler.md) | bekliyor | |
| [06-faz3-kapisi](steps/faz-3/06-faz3-kapisi.md) | bekliyor | |

Durum değerleri: bekliyor · yarım · tamam · atlandı

## Denenip alınmayanlar (en fazla 5 satır; eskiler history'ye)

(henüz yok)

## Son devir notları (en fazla 3; eskiler docs/history/<faz>.md'ye)

### faz-3/03-saha-ekrani — tamam (bac568e)
- Ne var: API /sites/{id}/gateways (GatewayHealthOut), /sites/{id}/power (SitePowerOut); web src/site (SitePage, Heatmap, heatmap.buildHeatmap/median/pctColor, GatewayPanel, PowerChart, hooks), charts/EChart.tsx (tree-shaken echarts), components/time.startOfDay (DST güvenli)
- Sonraki adımın kullanacağı: `/devices/$deviceId` rotası (yer tutucu), `<EChart option label>`, testlerde `vi.mock("../charts/EChart")`
- Çalıştır: sim (--control-port ile underperform enjekte) + collect + api + pnpm dev → /sites/1
- Karar: D-044
- Açık/sorun: sim bulut gölgesi string bazlı olduğundan bulutlu anda çok sapan çıkabiliyor (liste 8 ile sınırlı)

### faz-3/02-filo-genel-bakis — tamam (d7b2710)
- Ne var: apps/web/src/fleet (OverviewPage, SiteCard, hooks useSites/useSiteSummaries), live (store: applyMessage/aggregate/mergeSummary/siteHealth; useLive: /api/ws, yeniden bağlanma 1→30 sn), test/fakeWs.ts; api/live.py özetine site_id
- Sonraki adımın kullanacağı: `useLive([siteId])` → devices Map, `/sites/$siteId` rotası (şimdilik yer tutucu), `FakeWebSocket` test yardımcısı
- Çalıştır: sim + collect + api + `cd apps/web && pnpm dev` (10×35 sim ile canlı doğrulandı)
- Karar: D-043
- Açık/sorun: kısıtlama rozeti ve harita yok (kısıtlama verisi Faz 4/6'da, sahalarda koordinat yok)

### faz-3/01-web-iskelet — tamam (5907f8b)
- Ne var: apps/web (Vite+React+TS); src/api/client.ts (api<T>, ApiError, /api öneki, 401→refresh), auth/useAuth.ts (useMe/useLogin/useLogout), app/router.tsx (makeRouter), app/AppShell.tsx (menü, tema, dil, çıkış), components (KpiCard, StatusBadge, DataTable, format.formatSi/formatTime, theme), i18n tr/en
- Sonraki adımın kullanacağı: `api<T>("/sites")`, `<KpiCard>`, `<StatusBadge status>`, `<DataTable columns rows rowKey>`; yer tutucu rotalar router.tsx'te değiştirilecek
- Çalıştır: cd apps/web && pnpm dev (yanında uv run sunowl api)
- Karar: D-041 (/api öneki), D-042 (web yığını, tokenlar)
- Açık/sorun: girişten sonra hedef sayfaya dönüş (redirect) yok; ECharts kurulu, kullanım 05'te
