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

### faz-3/03-saha-ekrani — tamam (bac568e)
- Ne var: API /sites/{id}/gateways (GatewayHealthOut), /sites/{id}/power (SitePowerOut); web src/site (SitePage, Heatmap, heatmap.buildHeatmap/median/pctColor, GatewayPanel, PowerChart, hooks), charts/EChart.tsx (tree-shaken echarts), components/time.startOfDay (DST güvenli)
- Sonraki adımın kullanacağı: `/devices/$deviceId` rotası (yer tutucu), `<EChart option label>`, testlerde `vi.mock("../charts/EChart")`
- Çalıştır: sim (--control-port ile underperform enjekte) + collect + api + pnpm dev → /sites/1
- Karar: D-044
- Açık/sorun: sim bulut gölgesi string bazlı olduğundan bulutlu anda çok sapan çıkabiliyor (liste 8 ile sınırlı)

### faz-3/04-inverter-ekrani — tamam (1419c75)
- Ne var: API /devices/{id}/setpoint (SetpointOut), /profiles/{ad}/enums; web src/device (InverterPage, points: unitOf/formatPoint/dcInputs/stringInputs, hooks useDevice/useSetpoint/useDeviceEvents/useProfileEnums)
- Sonraki adımın kullanacağı: `formatPoint(name, value, fmt, enums)`, `/devices/{id}/series` (henüz grafik yok → 05), `<EChart>`
- Çalıştır: sim + collect + api + pnpm dev → /devices/<id>
- Karar: D-045
- Açık/sorun: ABB profilinde normalize active_power_limit_pct yok → "Gerçekleşen" şimdilik "—" (Faz 4)

### faz-3/05-grafikler — tamam (1a6a353)
- Ne var: web src/history (ChartsPage + parseSearch, csv.toCsv/downloadText, types), components/time (zonedMidnight, rangeFor, shiftDate, localDate), /charts rotası (validateSearch), menüde "Grafikler", inverter ekranında grafik bağlantısı
- Sonraki adımın kullanacağı: duman akışı giriş → / → /sites/1 → /devices/<id> → /charts?site=1&devices=<id>
- Çalıştır: sim + collect + api + pnpm dev → /charts
- Karar: D-046

### faz-3/06-faz3-kapisi — tamam (c7a1ae9)
- Ne var: scripts/gate_faz3.py (süreçleri başlatır, duman + Lighthouse), apps/web/e2e/smoke.cjs, evals/faz3_gate.json, docs/screens/01–07*.png; router'da tembel yüklenen Site/Inverter/Charts sayfaları
- Sonuç: duman testi 6/6 adım hatasız; FCP giriş 88 ms, filo 52 ms; Lighthouse mobil 93 (FCP 1,52 sn), masaüstü 100
- Sonraki adımın kullanacağı: komut uçları için /devices/{id}/setpoint (hedef=commands), InverterPage setpoint paneli
- Çalıştır: uv run python scripts/gate_faz3.py --json evals/faz3_gate.json
- Karar: D-047


## Faz 3 — Web arayüzü

| Adım | Durum | Commit |
| --- | --- | --- |
| [01-web-iskelet](../steps/faz-3/01-web-iskelet.md) | tamam | 5907f8b |
| [02-filo-genel-bakis](../steps/faz-3/02-filo-genel-bakis.md) | tamam | d7b2710 |
| [03-saha-ekrani](../steps/faz-3/03-saha-ekrani.md) | tamam | bac568e |
| [04-inverter-ekrani](../steps/faz-3/04-inverter-ekrani.md) | tamam | 1419c75 |
| [05-grafikler](../steps/faz-3/05-grafikler.md) | tamam | 1a6a353 |
| [06-faz3-kapisi](../steps/faz-3/06-faz3-kapisi.md) | tamam | c7a1ae9 |
