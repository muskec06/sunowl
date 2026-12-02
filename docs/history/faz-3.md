# Eski devir notları

### faz-3/01-web-iskelet — tamam (5907f8b)
- Ne var: apps/web (Vite+React+TS); src/api/client.ts (api<T>, ApiError, /api öneki, 401→refresh), auth/useAuth.ts (useMe/useLogin/useLogout), app/router.tsx (makeRouter), app/AppShell.tsx (menü, tema, dil, çıkış), components (KpiCard, StatusBadge, DataTable, format.formatSi/formatTime, theme), i18n tr/en
- Sonraki adımın kullanacağı: `api<T>("/sites")`, `<KpiCard>`, `<StatusBadge status>`, `<DataTable columns rows rowKey>`; yer tutucu rotalar router.tsx'te değiştirilecek
- Çalıştır: cd apps/web && pnpm dev (yanında uv run sunowl api)
- Karar: D-041 (/api öneki), D-042 (web yığını, tokenlar)
- Açık/sorun: girişten sonra hedef sayfaya dönüş (redirect) yok; ECharts kurulu, kullanım 05'te
