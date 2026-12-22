import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory, createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { FakeWebSocket } from "../test/fakeWs";
import { InverterPage } from "./InverterPage";

const DEVICE = {
  id: 13,
  site_id: 1,
  gateway: "GES01-GW1",
  name: "GES01-INV13",
  slave_id: 13,
  profile: "abb_trio_gt05",
  tags: ["string1"],
  nominal_kw: 27.6,
  enabled: true,
  status: "online",
  last_seen: "2026-06-21T07:00:00Z",
  last_values: {
    ac_power_w: 13_800,
    ac_voltage_v: 231.24,
    frequency_hz: 50.012,
    cos_phi: 1,
    dc1_power_w: 7000,
    dc1_voltage_v: 610.5,
    dc1_current_a: 11.47,
    dc1_state: 2,
    dc2_power_w: 7100,
    temp_inverter_c: 41.5,
    iso_resistance_mohm: 12.3,
    state: 6,
    alarm: 0,
    energy_day_wh: 52_000,
    energy_total_wh: 123_456_000,
    x_pt100_c: 35.2,
    x_dynamic_power_pct: 100,
    x_comm_board_present: 65_535,
    x_fuse_board_present: 1,
    string1_current_a: 5.7,
    string2_current_a: 0,
    string3_current_a: 5.8,
  },
  static_info: { serial_number: "SN-0013", model_code: "TRIO-27.6" },
};
const responses: Record<string, unknown> = {
  "/api/devices/13": DEVICE,
  "/api/devices/13/setpoint": {
    device_id: 13, target_pct: 60, target_status: "done", target_at: "2026-06-21T06:00:00Z", actual_pct: 100,
    actual_at: "2026-06-21T07:00:00Z",
  },
  "/api/events?device_id=13&limit=20": {
    items: [
      { id: 1, ts: "2026-06-21T06:30:00Z", site_id: 1, device_id: 13, kind: "comm", severity: "warning",
        code: "device_offline", message: "GES01-INV13 yanıt vermiyor", cleared_at: null },
      { id: 2, ts: "2026-06-21T06:40:00Z", site_id: 1, device_id: 13, kind: "alarm", severity: "critical",
        code: "string_open:1B", message: "GES01-INV13: string 1B akım yok", cleared_at: null },
    ],
    next_before_id: null,
  },
  "/api/profiles/abb_trio_gt05/enums?lang=tr": { state: { "6": "Run" }, alarm: { "0": "No Alarm" }, dc1_state: { "2": "MPPT" } },
  "/api/profiles/abb_trio_gt05/strings": { "1A": "string1_current_a", "1B": "string2_current_a", "1C": "string3_current_a" },
  "/api/sites": [{ id: 1, code: "GES01", name: "Saha 1", tz: "Europe/Istanbul", installed_kw: 966, curtail_mode: "dynamic" }],
};

function renderPage() {
  const root = createRootRoute();
  const page = createRoute({
    getParentRoute: () => root,
    path: "/devices/$deviceId",
    component: () => <InverterPage deviceId={13} socket={FakeWebSocket.factory} />,
  });
  const site = createRoute({ getParentRoute: () => root, path: "/sites/$siteId", component: () => null });
  const router = createRouter({
    routeTree: root.addChildren([page, site]),
    history: createMemoryHistory({ initialEntries: ["/devices/13"] }),
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("InverterPage", () => {
  beforeEach(async () => {
    FakeWebSocket.instances = [];
    await i18n.changeLanguage("tr");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => new Response(JSON.stringify(responses[url]), { status: url in responses ? 200 : 404 })),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows live, DC, identity, setpoint and events", async () => {
    renderPage();
    await screen.findByRole("heading", { name: "GES01-INV13" });
    expect(await screen.findByRole("link", { name: "← GES01" })).toHaveAttribute("href", "/sites/1");
    const kpi = screen.getByRole("region", { name: "Aktif güç" });
    expect(kpi).toHaveTextContent("13,8 kW");
    expect(kpi).toHaveTextContent("Nominal 27,6 kW · %50");

    const ac = screen.getByRole("region", { name: "AC" });
    expect(within(ac).getByText("231,2 V")).toBeInTheDocument();
    expect(within(ac).getByText("50,01 Hz")).toBeInTheDocument();
    const grid = await screen.findByRole("table", { name: "String akımları" });
    expect(within(grid).getByRole("cell", { name: "1B akım yok" })).toHaveTextContent("0,0");
    expect(within(grid).getByRole("cell", { name: "1A normal" })).toHaveTextContent("5,7");
    expect(within(grid).getByRole("rowheader")).toHaveTextContent("MPPT 1 · 5,8 A");
    const dc = screen.getByRole("region", { name: "DC girişleri" });
    expect(within(dc).getByRole("row", { name: /DC1/ })).toHaveTextContent("7 kW610,5 V11,47 AMPPT");
    expect(within(dc).getByRole("row", { name: /DC2/ })).toHaveTextContent("7,1 kW——");
    const id = screen.getByRole("region", { name: "Kimlik" });
    expect(within(id).getByText("SN-0013")).toBeInTheDocument();
    expect(within(id).getByText("Seri no")).toBeInTheDocument();
    const st = screen.getByRole("region", { name: "Durum" });
    expect(await within(st).findByText("Run")).toBeInTheDocument();
    expect(within(st).getByText("No Alarm")).toBeInTheDocument();

    const sp = screen.getByRole("region", { name: "Güç limiti" });
    expect(await within(sp).findByText("%60 · done")).toBeInTheDocument();
    expect(within(sp).getByRole("alert")).toHaveTextContent("Hedef ile cihaz değeri farklı");
    const ev = screen.getByRole("region", { name: "Olaylar" });
    expect(await within(ev).findByText("GES01-INV13 yanıt vermiyor")).toBeInTheDocument();
    expect(screen.getByText("Üreticiye özel değerler (4)")).toBeInTheDocument();
    expect(screen.getByText("PT100 sıcaklığı")).toBeInTheDocument();
    expect(screen.getByText("Sigorta kartı takılı").nextSibling).toHaveTextContent("Evet");
    expect(screen.getByText("Haberleşme kartı takılı").nextSibling).toHaveTextContent("—"); // 0xFFFF: not reported

    const ws = FakeWebSocket.last();
    act(() => ws.open());
    expect(ws.sent).toEqual([{ subscribe: [1] }]);
    act(() =>
      ws.push({
        type: "snapshot",
        sites: [1],
        devices: {
          "13": { site_id: 1, status: "offline", last_seen: null, ac_power_w: 20_000, energy_day_wh: 60_000,
            state: 7, alarm: 0, temp_inverter_c: 44 },
        },
      }),
    );
    expect(kpi).toHaveTextContent("20 kW");
    expect(screen.getByRole("region", { name: "İnverter sıcaklığı" })).toHaveTextContent("44,0 °C");
    expect(screen.getAllByText("Bağlantı yok").length).toBeGreaterThan(0);
    expect(within(st).getByText("? (7)")).toBeInTheDocument(); // live code without a label
  });

  it("reports a missing inverter", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: { code: "not_found", message: "x" } }), { status: 404 })));
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("İnverter bulunamadı");
  });

  it("reports a failed request instead of loading forever", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 500 })));
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("Veri alınamadı");
    expect(screen.getByRole("button", { name: "Yeniden dene" })).toBeInTheDocument();
    expect(screen.queryByText("Yükleniyor…")).toBeNull();
  });

  it("labels events by severity, not by device status", async () => {
    renderPage();
    const box = await screen.findByRole("region", { name: "Olaylar" });
    expect(await within(box).findByText("Kritik")).toBeInTheDocument();
    expect(within(box).queryByText("Arıza")).toBeNull();
  });
});
