import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { AnalyticsPage } from "./AnalyticsPage";
import { monthRange } from "./api";

const e = (site: string, mwh: number) => ({
  period: "*",
  site,
  device: null,
  energy_kwh: mwh * 1000,
  curtail_loss_kwh: 12,
  curtailed_h: 3.5,
  availability_pct: site === "GES02" ? null : 99.5,
  pr: site === "GES02" ? null : 0.8423,
  pr_days: site === "GES02" ? 0 : 21,
});

let urls: string[] = [];

describe("AnalyticsPage", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    urls = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        urls.push(url);
        if (url === "/api/sites") return new Response(JSON.stringify([{ id: 7, code: "GES01", name: "S1", tz: "Europe/Istanbul", installed_kw: 966, curtail_mode: "dynamic" }]));
        if (url.startsWith("/api/analytics/energy"))
          return new Response(JSON.stringify({ start: "", end: "", group: "total", rows: [e("GES01", 4.2), e("GES02", 3)], total: e("*", 7.2) }));
        return new Response(
          JSON.stringify({
            start: "",
            end: "",
            threshold: 0.95,
            devices: [{ site: "GES01", device: "GES01-INV14", index: 0.881, baseline: 1.02, days: 7, days_below: 6, flagged: true, daily: [] }],
          }),
        );
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows site energy for the month and flagged inverters", async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <AnalyticsPage />
      </QueryClientProvider>,
    );
    const energy = screen.getByRole("region", { name: "Enerji" });
    expect((await within(energy).findByText("GES01")).closest("tr")).toHaveTextContent("GES014,20123,599,584,2 · 21 gün");
    expect(within(energy).getByText("GES02").closest("tr")).toHaveTextContent("–");
    const pdf = await within(energy).findByRole("link", { name: "GES01 PDF" });
    expect(pdf.getAttribute("href")).toMatch(/^\/api\/reports\/site\/7\?start=\d{4}-\d{2}-01&end=\d{4}-\d{2}-\d{2}&format=pdf&lang=tr$/);
    expect(within(energy).getByRole("link", { name: "GES01 Excel" }).getAttribute("href")).toContain("format=xlsx");
    expect(within(energy).queryByRole("link", { name: "GES02 PDF" })).toBeNull(); // unknown site id
    expect(within(energy).getByText("Toplam").closest("tr")).toHaveTextContent("7,20");
    expect(within(energy).getByText(/Toplam PR yalnız şu sahalardan: GES01/)).toBeInTheDocument();
    const perf = screen.getByRole("region", { name: "Düşük performans" });
    expect((await within(perf).findByText("GES01-INV14")).closest("tr")).toHaveTextContent("%88,16/7");
    expect(urls.some((u) => /\/api\/analytics\/energy\?start=\d{4}-\d{2}-01&end=.*&group=total/.test(u))).toBe(true);
    expect(urls.some((u) => u.includes("days=7&flagged_only=true"))).toBe(true);
  });

  it("does not call a failed request 'no data' or 'no weak inverter'", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 500 })));
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <AnalyticsPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("Veri alınamadı");
    expect(await screen.findAllByText("Bu veri alınamadı.")).toHaveLength(2);
    expect(screen.queryByText(/hesaplanmış veri yok/)).toBeNull();
  });
});

describe("monthRange", () => {
  it("knows month lengths", () => {
    expect(monthRange("2026-02")).toEqual(["2026-02-01", "2026-02-28"]);
    expect(monthRange("2028-02")).toEqual(["2028-02-01", "2028-02-29"]);
    expect(monthRange("2026-12")).toEqual(["2026-12-01", "2026-12-31"]);
  });
});
