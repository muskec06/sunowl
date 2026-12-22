import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory, createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { FakeWebSocket } from "../test/fakeWs";
import { SitePage } from "./SitePage";

vi.mock("../charts/EChart", () => ({
  EChart: ({ label }: { label: string }) => <div role="img" aria-label={label} />,
  token: (_: string, f: string) => f,
}));

const devices = [1, 2, 3, 4].map((i) => ({
  id: 10 + i,
  site_id: 1,
  gateway: "GES01-GW1",
  name: `GES01-INV${i}`,
  slave_id: i,
  profile: "abb_trio_gt05",
  tags: [i <= 2 ? "string-A" : "string-B"],
  nominal_kw: 27.6,
  enabled: true,
  status: "unknown",
  last_seen: null,
}));
const responses: Record<string, unknown> = {
  "/api/sites": [{ id: 1, code: "GES01", name: "Saha 1", tz: "Europe/Istanbul", installed_kw: 110.4, curtail_mode: "dynamic" }],
  "/api/sites/1/summary": {
    site_id: 1, ts: "", power_w: 0, energy_today_wh: 0, installed_kw: 110.4, devices: 4, online: 4, offline: 0,
    unknown: 0, active_alarms: 0, gateways_up: 1, gateways_down: 0, cos_phi: 0.987, reactive_var: -2300,
  },
  "/api/sites/1/reactive": {
    site_id: 1, month: "2026-06", days: 10, import_wh: 200_000,
    ind: { varh: 10_000, pct: 5, limit_pct: 20, status: "ok" },
    cap: { varh: 40_000, pct: 20, limit_pct: 15, status: "over" },
  },
  "/api/sites/1/devices": devices,
  "/api/sites/1/gateways": [
    {
      gateway_id: 5, code: "GES01-GW1", connected: true, ts: null, p50_ms: 42, p95_ms: 61, error_rate: 0.002,
      fast_round_s: 4.4, last_ok_at: "2026-06-21T07:00:00Z", devices_online: 4, devices_offline: 0, devices_unknown: 0,
    },
  ],
};
const live = (p: number | null, status = "online") => ({
  site_id: 1, status, last_seen: null, ac_power_w: p, energy_day_wh: 1000, state: null, alarm: null, temp_inverter_c: null,
});

function renderPage() {
  const root = createRootRoute();
  const page = createRoute({
    getParentRoute: () => root,
    path: "/sites/$siteId",
    component: () => <SitePage siteId={1} socket={FakeWebSocket.factory} />,
  });
  const other = createRoute({ getParentRoute: () => root, path: "/devices/$deviceId", component: () => null });
  const home = createRoute({ getParentRoute: () => root, path: "/", component: () => null });
  const router = createRouter({
    routeTree: root.addChildren([page, other, home]),
    history: createMemoryHistory({ initialEntries: ["/sites/1"] }),
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

let failing = false;

describe("SitePage", () => {
  beforeEach(async () => {
    FakeWebSocket.instances = [];
    failing = false;
    await i18n.changeLanguage("tr");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (failing) return new Response("{}", { status: 500 });
        if (url.startsWith("/api/sites/1/power?")) {
          expect(url).toMatch(/from=.*Z&to=.*Z/);
          return new Response(JSON.stringify({ site_id: 1, bucket: "5m", unit: "W", points: [["2026-06-21T07:00:00Z", 1000]] }));
        }
        return new Response(JSON.stringify(responses[url]), { status: url in responses ? 200 : 404 });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("renders the live heatmap with peer outliers, gateway health and the power curve", async () => {
    renderPage();
    await screen.findByRole("heading", { name: /GES01/ });
    const heat = await screen.findByRole("region", { name: "İnverter ısı haritası" });
    await within(heat).findByRole("link", { name: "GES01-INV1: Bilinmiyor" });
    expect(screen.getByRole("img", { name: "Bugünkü güç eğrisi" })).toBeInTheDocument();
    const gw = screen.getByRole("region", { name: "Gateway sağlığı" });
    expect(within(gw).getByText("42 / 61 ms")).toBeInTheDocument();
    expect(within(gw).getByText("%0,2")).toBeInTheDocument();

    const ws = FakeWebSocket.last();
    act(() => ws.open());
    expect(ws.sent).toEqual([{ subscribe: [1] }]);
    act(() =>
      ws.push({
        type: "snapshot",
        sites: [1],
        devices: { "11": live(22_080), "12": live(22_080), "13": live(13_800), "14": live(null, "offline") },
      }),
    );
    const outlierCell = within(heat).getByRole("link", { name: "GES01-INV3: %50" });
    expect(outlierCell).toHaveAttribute("data-outlier", "true");
    expect(outlierCell).toHaveAttribute("href", "/devices/13");
    expect(within(heat).getByText("GES01-INV3: %50 (saha medyanı %80)")).toBeInTheDocument();
    expect(within(heat).getByRole("link", { name: "GES01-INV4: Bağlantı yok" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Anlık güç" })).toHaveTextContent("57,96 kW");

    await userEvent.setup().click(within(heat).getByRole("radio", { name: "Durum" }));
    expect(within(heat).getByRole("radio", { name: "Durum" })).toHaveAttribute("aria-checked", "true");
    expect(within(heat).getByRole("link", { name: "GES01-INV1: %80" }).style.background).toBe("");

    act(() => ws.push({ type: "delta", ts: "", devices: { "13": { ac_power_w: 22_000 } } }));
    expect(within(heat).getByText("Akranlarından belirgin sapan inverter yok")).toBeInTheDocument();
  });

  it("says so when the server fails, instead of looking healthy", async () => {
    failing = true;
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("Veri alınamadı");
    const heat = screen.getByRole("region", { name: "İnverter ısı haritası" });
    expect(heat).toHaveTextContent("Bu veri alınamadı.");
    expect(heat).not.toHaveTextContent("Akranlarından belirgin sapan inverter yok");
    expect(screen.getByRole("region", { name: "Gateway sağlığı" })).toHaveTextContent("Bu veri alınamadı.");
    expect(screen.queryByText(/%0/)).toBeNull();
  });

  it("does not claim a peer comparison without live data", async () => {
    renderPage();
    const heat = await screen.findByRole("region", { name: "İnverter ısı haritası" });
    expect(await within(heat).findByText("Akran karşılaştırması için yeterli canlı üretim verisi yok")).toBeInTheDocument();
  });

  it("shows the month's reactive ratios against the limits", async () => {
    renderPage();
    const card = await screen.findByRole("region", { name: "Reaktif enerji (bu ay)" });
    await within(card).findByText("Sınır aşıldı");
    expect(within(card).getByText("Normal")).toBeInTheDocument();
    expect(within(card).getByText("%20")).toBeInTheDocument();
    expect(within(card).getByText("0,987")).toBeInTheDocument();
    expect(within(card).getByText("-2,3 kvar")).toBeInTheDocument();
    expect(within(card).getByRole("meter", { name: "Kapasitif" })).toHaveAttribute("aria-valuenow", "20");
    expect(within(card).getByText(/200 kWh \(10 gün\)/)).toBeInTheDocument();
  });
});
