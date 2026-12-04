import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  RouterProvider,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
} from "@tanstack/react-router";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { AlarmsPage } from "./AlarmsPage";
import { alarmQuery } from "./api";

let role = "operator";
let calls: { method: string; url: string; body: unknown }[] = [];

const ALARMS = [
  {
    id: 9,
    ts: "2026-06-21T09:50:00Z",
    site_id: 1,
    site: "GES01",
    device_id: 12,
    device: "GES01-INV12",
    severity: "critical",
    code: "alarm:38",
    message: "GES01-INV12: Riso Low (E025)",
    cleared_at: null,
    ack_at: null,
    ack_by: null,
    repeats: 2,
    notes: [
      { ts: "2026-06-21T10:00:00Z", by: "a@demo.io", text: "ekip yolda" },
    ],
  },
  {
    id: 8,
    ts: "2026-06-21T09:40:00Z",
    site_id: 1,
    site: "GES01",
    device_id: null,
    device: null,
    severity: "warning",
    code: "gateway_down",
    message: "GES01-GW1: gateway bağlantısı yok",
    cleared_at: null,
    ack_at: "2026-06-21T09:45:00Z",
    ack_by: "a@demo.io",
    repeats: 0,
    notes: [],
  },
];

const MAINT = {
  id: 4,
  site_id: 1,
  gateway_id: null,
  device_id: null,
  scope: "GES01",
  code: null,
  kind: "maintenance",
  starts_at: "2026-06-21T07:00:00Z",
  ends_at: "2099-06-21T11:00:00Z",
  ended_at: null,
  active: true,
  reason: "inverter değişimi",
  created_by: "o@demo.io",
  created_at: "2026-06-21T07:00:00Z",
};

function renderPage() {
  const root = createRootRoute();
  const page = createRoute({
    getParentRoute: () => root,
    path: "/alarms",
    component: () => <AlarmsPage />,
  });
  const dev = createRoute({
    getParentRoute: () => root,
    path: "/devices/$deviceId",
    component: () => null,
  });
  const router = createRouter({
    routeTree: root.addChildren([page, dev]),
    history: createMemoryHistory({ initialEntries: ["/alarms"] }),
  });
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("AlarmsPage", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    calls = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        calls.push({
          method,
          url,
          body: init?.body ? JSON.parse(String(init.body)) : undefined,
        });
        if (url === "/api/auth/me")
          return new Response(
            JSON.stringify({
              id: 1,
              org_id: "demo",
              email: "o@demo.io",
              name: "",
              role,
            }),
          );
        if (url === "/api/sites")
          return new Response(
            JSON.stringify([
              {
                id: 1,
                code: "GES01",
                name: "S",
                tz: "Europe/Istanbul",
                installed_kw: 1,
                curtail_mode: "dynamic",
              },
            ]),
          );
        if (url.startsWith("/api/alarms?"))
          return new Response(
            JSON.stringify({ items: ALARMS, next_before_id: null }),
          );
        if (url.startsWith("/api/maintenance?"))
          return new Response(JSON.stringify([MAINT]));
        if (url === "/api/sites/1/gateways")
          return new Response(JSON.stringify([{ gateway_id: 5, code: "GES01-GW1" }]));
        if (url === "/api/sites/1/devices") return new Response("[]");
        if (method === "POST" && url.startsWith("/api/maintenance"))
          return new Response(JSON.stringify(MAINT), { status: 201 });
        if (method === "POST") return new Response(JSON.stringify(ALARMS[0]));
        return new Response("{}", { status: 404 });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("lists alarms with severity, links, acknowledge and notes", async () => {
    role = "operator";
    renderPage();
    const list = await screen.findByRole("region", { name: "Alarm merkezi" });
    const [first, second] = await within(list).findAllByRole("listitem");
    expect(first).toHaveTextContent("Kritik");
    expect(first).toHaveTextContent("Riso Low (E025)");
    expect(first).toHaveTextContent("2 kez tekrarladı");
    expect(first).toHaveAttribute("data-state", "open");
    expect(
      within(first!).getByRole("link", { name: "GES01-INV12" }),
    ).toHaveAttribute("href", "/devices/12");
    expect(second).toHaveAttribute("data-state", "acked");
    expect(second).toHaveTextContent("Onaylayan a@demo.io");
    expect(
      within(second!).queryByRole("button", { name: "Onayla" }),
    ).toBeNull();

    fireEvent.click(
      await within(first!).findByRole("button", { name: "Onayla" }),
    );
    await vi.waitFor(() =>
      expect(
        calls.some((c) => c.method === "POST" && c.url === "/api/alarms/9/ack"),
      ).toBe(true),
    );

    fireEvent.click(within(first!).getByRole("button", { name: "Notlar (1)" }));
    expect(within(first!).getByText("ekip yolda")).toBeInTheDocument();
    fireEvent.change(
      within(first!).getByRole("textbox", { name: "Not ekle" }),
      { target: { value: "sigorta" } },
    );
    fireEvent.click(within(first!).getByRole("button", { name: "Not ekle" }));
    await vi.waitFor(() =>
      expect(calls.find((c) => c.url === "/api/alarms/9/notes")?.body).toEqual({
        text: "sigorta",
      }),
    );
  });

  it("filters by site, severity and state", async () => {
    renderPage();
    await screen.findAllByRole("listitem");
    fireEvent.change(screen.getByRole("combobox", { name: "Saha" }), {
      target: { value: "1" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "Bilgi" }));
    fireEvent.change(screen.getByRole("combobox", { name: "Durum" }), {
      target: { value: "closed" },
    });
    await vi.waitFor(() =>
      expect(calls.at(-1)?.url).toBe(
        "/api/alarms?state=closed&site_id=1&severity=critical%2Cwarning&limit=100",
      ),
    );
  });

  it("is read-only for viewers", async () => {
    role = "viewer";
    renderPage();
    const items = await screen.findAllByRole("listitem");
    expect(
      within(items[0]!).queryByRole("button", { name: "Onayla" }),
    ).toBeNull();
  });

  it("omits the severity filter when all are selected", () => {
    expect(
      alarmQuery({
        state: "active",
        severity: ["critical", "warning", "info"],
      }).toString(),
    ).toBe("state=active");
  });
  it("maintenance tab: lists, starts and ends a window", async () => {
    role = "operator";
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: "Bakım" }));
    const list = await screen.findByRole("region", { name: "Bakım ve susturmalar" });
    const [item] = await within(list).findAllByRole("listitem");
    expect(item).toHaveTextContent("inverter değişimi");
    expect(item).toHaveTextContent("Sürüyor");
    const form = screen.getByRole("form", { name: "Yeni bakım penceresi" });
    fireEvent.change(await within(form).findByRole("combobox", { name: "Kapsam" }), { target: { value: "gw:5" } });
    fireEvent.change(within(form).getByRole("textbox", { name: "Neden" }), { target: { value: "pano bakımı" } });
    fireEvent.click(within(form).getByRole("button", { name: "Başlat" }));
    await vi.waitFor(() =>
      expect(calls.find((c) => c.method === "POST" && c.url === "/api/maintenance")?.body).toEqual({
        site_id: 1,
        gateway_id: 5,
        hours: 4,
        reason: "pano bakımı",
      }),
    );
    fireEvent.click(within(item!).getByRole("button", { name: "Bitir" }));
    await vi.waitFor(() => expect(calls.some((c) => c.url === "/api/maintenance/4/end")).toBe(true));
  });
});
