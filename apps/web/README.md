# SunOwl web

React + TypeScript + Vite arayüzü (PWA hedefi, D-016). TanStack Query/Router, Tailwind v4, i18next (tr/en), ECharts.

```
pnpm install
pnpm dev            # http://localhost:5173 ; /api → sunowl api (127.0.0.1:8000, SUNOWL_API ile değişir)
pnpm exec tsc -b ; pnpm exec vitest run ; pnpm build
```

- API çağrıları `/api` önekiyle yapılır; vekil sunucu öneki kırpar (D-041). Canlı akış: `/api/ws`.
- Tasarım tokenları `src/index.css` (koyu/açık tema, Okabe-Ito durum renkleri; durum her zaman simge + metinle).
- Bileşenler: `KpiCard`, `StatusBadge`, `DataTable`; biçimlendirme `components/format.ts` (SI önekleri, Europe/Istanbul saati).
