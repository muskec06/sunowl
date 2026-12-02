# Eski devir notları

### faz-3/01-web-iskelet — tamam (5907f8b)
- Ne var: apps/web (Vite+React+TS); src/api/client.ts (api<T>, ApiError, /api öneki, 401→refresh), auth/useAuth.ts (useMe/useLogin/useLogout), app/router.tsx (makeRouter), app/AppShell.tsx (menü, tema, dil, çıkış), components (KpiCard, StatusBadge, DataTable, format.formatSi/formatTime, theme), i18n tr/en
- Sonraki adımın kullanacağı: `api<T>("/sites")`, `<KpiCard>`, `<StatusBadge status>`, `<DataTable columns rows rowKey>`; yer tutucu rotalar router.tsx'te değiştirilecek
- Çalıştır: cd apps/web && pnpm dev (yanında uv run sunowl api)
- Karar: D-041 (/api öneki), D-042 (web yığını, tokenlar)
- Açık/sorun: girişten sonra hedef sayfaya dönüş (redirect) yok; ECharts kurulu, kullanım 05'te

### faz-3/02-filo-genel-bakis — tamam (d7b2710)
- Ne var: apps/web/src/fleet (OverviewPage, SiteCard, hooks useSites/useSiteSummaries), live (store: applyMessage/aggregate/mergeSummary/siteHealth; useLive: /api/ws, yeniden bağlanma 1→30 sn), test/fakeWs.ts; api/live.py özetine site_id
- Sonraki adımın kullanacağı: `useLive([siteId])` → devices Map, `/sites/$siteId` rotası (şimdilik yer tutucu), `FakeWebSocket` test yardımcısı
- Çalıştır: sim + collect + api + `cd apps/web && pnpm dev` (10×35 sim ile canlı doğrulandı)
- Karar: D-043
- Açık/sorun: kısıtlama rozeti ve harita yok (kısıtlama verisi Faz 4/6'da, sahalarda koordinat yok)
