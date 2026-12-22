import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory, createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { FakeWebSocket } from "../test/fakeWs";
import { OverviewPage } from "./OverviewPage";
import { SitesPage } from "./SitesPage";

const SITES = [
  { id: 1, code: "GES01", name: "Saha 1", tz: "Europe/Istanbul", installed_kw: 1000, curtail_mode: "dynamic" },
  { id: 2, code: "GES02", name: "Saha 2", tz: "Europe/Istanbul", installed_kw: 1000, curtail_mode: "dynamic" },
];
const summary = (id: number, o: object = {}) => ({
  site_id: id,
  ts: "2026-06-21T07:00:00Z",
  power_w: 100_000,
  energy_today_wh: 1_000_000,
  installed_kw: 1000,
  devices: 2,
  online: 2,
  offline: 0,
  unknown: 0,
  active_alarms: 0,
  gateways_up: 1,
  gateways_down: 0,
  ...o,
});
const live = (site_id: number, status: string, p: number, e: number) => ({
  site_id,
  status,
  last_seen: null,
  ac_power_w: p,
  energy_day_wh: e,
  state: null,
  alarm: null,
  temp_inverter_c: null,
});

function renderPage(Page = OverviewPage) {
  const root = createRootRoute();
  const page = createRoute({
    getParentRoute: () => root,
    path: "/",
    component: () => <Page socket={FakeWebSocket.factory} />,
  });
  const site = createRoute({ getParentRoute: () => root, path: "/sites/$siteId", component: () => null });
  const router = createRouter({
    routeTree: root.addChildren([page, site]),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

let failing: string[] = [];

describe("OverviewPage", () => {
  beforeEach(async () => {
    FakeWebSocket.instances = [];
    failing = [];
    await i18n.changeLanguage("tr");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (failing.includes(url)) return new Response("{}", { status: 500 });
        const body =
          url === "/api/sites"
            ? SITES
            : url === "/api/alarms/summary"
              ? [{ site_id: 2, critical: 1, warning: 1, info: 0, unacked: 2 }]
              : url === "/api/sites/1/summary"
              ? summary(1, { curtailed: 2, curtail_min_pct: 30, curtail_max_pct: 30 })
              : summary(2, { active_alarms: 2, worst_alarm: "critical", offline: 1, online: 1 });
        return new Response(JSON.stringify(body), { status: 200 });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows KPIs and site cards from REST, then live values from the WebSocket", async () => {
    renderPage();
    const card2 = await screen.findByRole("link", { name: "GES02 Saha 2" });
    expect(within(card2).getByText("Arıza")).toBeInTheDocument(); // alarms -> fault badge
    expect(await within(card2).findByText("(1 kritik)")).toBeInTheDocument();
    expect(within(card2).getByText("1/2")).toBeInTheDocument();
    const power = await screen.findByRole("region", { name: "Anlık güç" });
    expect(power).toHaveTextContent("200 kW");
    expect(power).toHaveTextContent("Kurulu güç 2 MW · %10");
    expect(screen.getByRole("region", { name: "Aktif alarm" })).toHaveTextContent("2");

    const ws = FakeWebSocket.last();
    act(() => ws.open());
    expect(ws.sent).toEqual([{ subscribe: [1, 2] }]);
    act(() =>
      ws.push({
        type: "snapshot",
        sites: [1, 2],
        devices: {
          "1": live(1, "online", 300_000, 500_000),
          "2": live(1, "online", 200_000, 500_000),
          "3": live(2, "online", 400_000, 1_000_000),
          "4": live(2, "offline", 0, 250_000),
        },
      }),
    );
    expect(screen.getByRole("status")).toHaveTextContent("Canlı");
    expect(power).toHaveTextContent("900 kW");
    act(() => ws.push({ type: "delta", ts: "", devices: { "1": { ac_power_w: 1_100_000 } } }));
    expect(power).toHaveTextContent("1,7 MW");
    expect(screen.getByRole("region", { name: "Bugünkü üretim" })).toHaveTextContent("2,25 MWh");
    const card1 = screen.getByRole("link", { name: "GES01 Saha 1" });
    expect(within(card1).getByRole("meter")).toHaveAttribute("aria-valuenow", "100");
    expect(card1).toHaveAttribute("href", "/sites/1");
    expect(card1).toHaveTextContent("Kısıtlı %30 · 2 inverter"); // low output is explained
    expect(card2).not.toHaveTextContent("Kısıtlı");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("names the sites whose summary failed instead of counting them as zero", async () => {
    failing = ["/api/sites/2/summary"];
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("Veri alınamadı. Bağlantı veya sunucu hatası. (GES02)");
    failing = [];
    fireEvent.click(screen.getByRole("button", { name: "Yeniden dene" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });

  it("shows dashes, not zeros, when no summary arrives", async () => {
    failing = ["/api/sites/1/summary", "/api/sites/2/summary"];
    renderPage();
    await screen.findByRole("alert");
    expect(screen.getByRole("region", { name: "Aktif alarm" })).toHaveTextContent("—");
    expect(screen.getByRole("region", { name: "Anlık güç" })).not.toHaveTextContent("0 W");
  });

  it("lists the sites in a sortable table, worst status first", async () => {
    renderPage(SitesPage);
    const table = await screen.findByRole("table", { name: "Sahalar" });
    await within(table).findByText("Kısıtlı %30");
    const codes = () => within(table).getAllByRole("link").map((l) => l.textContent?.slice(0, 5));
    expect(codes()).toEqual(["GES01", "GES02"]);
    expect(within(table).getByRole("row", { name: /GES01/ })).toHaveTextContent("%10"); // 100 kW of 1 MW
    fireEvent.click(within(table).getByRole("button", { name: "Durum" }));
    expect(codes()).toEqual(["GES02", "GES01"]);
    expect(within(table).getAllByRole("link")[0]).toHaveAttribute("href", "/sites/2");
  });
});
