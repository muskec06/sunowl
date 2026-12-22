import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { PlanPage } from "./PlanPage";
import { dayRange } from "./HolidayPanel";
import { type SitePlan, parseTiers, setpointSteps } from "./api";

let lastSeries: string[] = [];
vi.mock("../charts/EChart", () => ({
  EChart: ({ option, label }: { option: { series?: { name: string }[] }; label: string }) => {
    lastSeries = (option.series ?? []).map((s) => s.name);
    return <div role="img" aria-label={label} />;
  },
  token: (_: string, fallback: string) => fallback,
}));

const YEAR = new Date().getFullYear();
let role = "admin";
let calls: { method: string; url: string; body: unknown }[] = [];

const PLAN = {
  start: "2026-06-21T21:00:00Z",
  end: "2026-06-23T21:00:00Z",
  prices: [{ ts: "2026-06-22T09:00:00Z", price: -1, source: "sim" }],
  sites: [
    {
      site_id: 1,
      code: "GES01",
      auto_curtail: false,
      devices: 35,
      bands: [{ start: "2026-06-22T09:00:00Z", end: "2026-06-22T11:00:00Z", min_pct: 0, max_pct: 0, devices: 35, rules: ["neg ≤0"] }],
    },
    { site_id: 2, code: "GES02", auto_curtail: true, devices: 35, bands: [] },
  ],
  invalid_rules: ["broken"],
};
const RULES = [
  { id: 4, kind: "price", name: "neg", enabled: true, spec: { tiers: [{ max_price: 0, pct: 0 }] }, updated_at: "", updated_by: "a" },
  { id: 5, kind: "schedule", name: "noon", enabled: false, spec: { days: [0, 1], start: "11:00", end: "14:00", preset: "low", holidays: "skip", valid_to: "2026-12-31", except_dates: ["2026-07-01"] }, updated_at: "", updated_by: "a" },
];

function renderPage() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <PlanPage />
    </QueryClientProvider>,
  );
}

describe("PlanPage", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    calls = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        if (url === "/api/auth/me") return new Response(JSON.stringify({ id: 1, org_id: "demo", email: "a@demo.io", name: "", role }));
        if (url.startsWith("/api/curtail/plan")) return new Response(JSON.stringify(PLAN));
        if (url === "/api/curtail/rules" && method === "GET") return new Response(JSON.stringify(RULES));
        if (url === "/api/holidays" && method === "GET") return new Response(JSON.stringify([{ day: `${YEAR}-05-19`, name: "Gençlik" }]));
        if (url.startsWith("/api/holidays")) return new Response("[]");
        return new Response("{}", { status: method === "POST" ? 201 : 200 });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("keeps the fields the rule form does not show", async () => {
    renderPage();
    const rules = await screen.findByRole("region", { name: "Kurallar" });
    const li = (await within(rules).findByText("noon")).closest("li")!;
    expect(li).toHaveTextContent("tatilde uygulama · … – 2026-12-31 · hariç: 2026-07-01");
    fireEvent.click(await within(li).findByRole("button", { name: "Düzenle" }));
    fireEvent.change(screen.getByLabelText("Tatil günlerinde"), { target: { value: "only" } });
    fireEvent.click(screen.getByRole("button", { name: "Kaydet" }));
    await vi.waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")!.body as { spec: unknown };
    expect(body.spec).toMatchObject({ holidays: "only", valid_to: "2026-12-31", except_dates: ["2026-07-01"], preset: "low" });
  });

  it("adds a holiday range and the missing fixed holidays, removes a day", async () => {
    renderPage();
    const box = await screen.findByRole("region", { name: "Tatil günleri" });
    fireEvent.click(await within(box).findByRole("button", { name: `${YEAR} sabit resmî tatillerini ekle (6 gün)` }));
    fireEvent.click(within(box).getByRole("button", { name: `${YEAR}-05-19 tatilini sil` }));
    fireEvent.change(within(box).getByLabelText("İlk gün"), { target: { value: "2027-02-27" } });
    fireEvent.change(within(box).getByLabelText(/Son gün/), { target: { value: "2027-03-01" } });
    fireEvent.change(within(box).getByLabelText(/Ad/), { target: { value: "Bakım" } });
    fireEvent.submit(within(box).getByRole("form", { name: "Tatil ekle" }));
    await vi.waitFor(() => expect(calls.filter((c) => c.url.startsWith("/api/holidays") && c.method !== "GET").length).toBeGreaterThanOrEqual(2));
    const last = calls.filter((c) => c.url === "/api/holidays" && c.method === "POST").at(-1);
    expect((last?.body as { days: unknown[] }).days).toContainEqual({ day: "2027-02-28", name: "Bakım" });
    expect(dayRange("2027-03-01", "2027-02-01")).toBeNull();
    expect(dayRange("2027-01-01", "")).toEqual(["2027-01-01"]);
  });

  it("shows prices, setpoint bands, invalid rules and the rule list", async () => {
    renderPage();
    const table = await screen.findByRole("region", { name: "Sahalar" });
    const row = await within(table).findByText("GES01");
    expect(row.closest("tr")).toHaveTextContent("%0 · 35/35 · neg ≤0");
    expect(within(table).getByText("GES02").closest("tr")).toHaveTextContent("Kısıtlama yok");
    expect(lastSeries).toEqual(["PTF (TL/MWh)", "GES01 güç limiti %"]);
    expect(screen.getByRole("alert")).toHaveTextContent("broken");
    const rules = screen.getByRole("region", { name: "Kurallar" });
    expect(await within(rules).findByText("PTF 0:0")).toBeInTheDocument();
    expect(within(rules).getByText(/Pzt Sal 11:00–14:00 düşük/)).toBeInTheDocument();
    expect(within(rules).getByText("pasif")).toBeInTheDocument();
  });

  it("lets admins switch auto mode and create a price rule", async () => {
    role = "admin";
    renderPage();
    const auto = await screen.findByRole("checkbox", { name: "GES01 otomatik kısıtlama" });
    await vi.waitFor(() => expect(auto).not.toBeDisabled());
    fireEvent.click(auto);
    await vi.waitFor(() =>
      expect(calls.find((c) => c.url === "/api/sites/1/auto-curtail")).toMatchObject({ method: "PUT", body: { enabled: true } }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Yeni kural" }));
    const form = screen.getByRole("form", { name: "Kural düzenleyici" });
    fireEvent.change(within(form).getByRole("textbox", { name: "Ad" }), { target: { value: "ptf" } });
    fireEvent.change(within(form).getByRole("combobox", { name: "Tür" }), { target: { value: "price" } });
    fireEvent.change(within(form).getByRole("textbox", { name: /Kademeler/ }), { target: { value: "0:0, 500:low, 1000:60" } });
    fireEvent.change(within(form).getByRole("spinbutton", { name: "Histerezis (TL/MWh)" }), { target: { value: "25" } });
    fireEvent.change(within(form).getByRole("textbox", { name: "Sahalar (boş = tümü)" }), { target: { value: "GES01, GES02" } });
    fireEvent.click(within(form).getByRole("button", { name: "Kaydet" }));
    await vi.waitFor(() =>
      expect(calls.find((c) => c.url === "/api/curtail/rules" && c.method === "POST")?.body).toEqual({
        kind: "price",
        name: "ptf",
        enabled: true,
        spec: {
          sites: ["GES01", "GES02"],
          tags: [],
          priority: 0,
          tiers: [
            { max_price: 0, pct: 0 },
            { max_price: 500, preset: "low" },
            { max_price: 1000, pct: 60 },
          ],
          hysteresis: 25,
          min_hold_h: 1,
        },
      }),
    );
  });

  it("is read-only for operators", async () => {
    role = "operator";
    renderPage();
    const auto = await screen.findByRole("checkbox", { name: "GES01 otomatik kısıtlama" });
    await screen.findByText("PTF 0:0");
    expect(auto).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Yeni kural" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Sil" })).toBeNull();
  });
});

describe("plan helpers", () => {
  it("parses tiers and builds setpoint steps", () => {
    expect(parseTiers("-5:0, 400:med")).toEqual([
      { max_price: -5, pct: 0 },
      { max_price: 400, preset: "med" },
    ]);
    expect(parseTiers("abc")).toBeNull();
    expect(parseTiers("")).toBeNull();
    const site = PLAN.sites[0] as SitePlan;
    expect(setpointSteps(site, PLAN.start, PLAN.end)).toEqual([
      [PLAN.start, 100],
      ["2026-06-22T09:00:00Z", 0],
      ["2026-06-22T11:00:00Z", 100],
      [PLAN.end, 100],
    ]);
  });
});

describe("DryRunPanel", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("runs a dry run for the chosen days and shows the impact", async () => {
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        urls.push(url);
        const imp = (site: string, kwh: number) => ({ site, curtailed_kwh: kwh, lost_try: 0, avoided_try: 12, net_try: -12, unpriced_kwh: 0 });
        return new Response(
          JSON.stringify({
            start: "",
            end: "",
            total: { ...imp("*", 5), unpriced_kwh: 1.5 },
            sites: [imp("GES01", 5), imp("GES02", 0)],
            hourly: [],
            no_profile: ["GES03"],
            auto_only: true,
          }),
        );
      }),
    );
    await i18n.changeLanguage("tr");
    const { DryRunPanel } = await import("./DryRunPanel");
    render(
      <QueryClientProvider client={new QueryClient()}>
        <DryRunPanel />
      </QueryClientProvider>,
    );
    const panel = screen.getByRole("region", { name: "Kuru çalıştırma" });
    fireEvent.change(within(panel).getByLabelText("İlk gün"), { target: { value: "2026-06-15" } });
    fireEvent.change(within(panel).getByRole("combobox", { name: "Gün sayısı" }), { target: { value: "7" } });
    fireEvent.click(within(panel).getByRole("checkbox", { name: "Yalnız otomatik sahalar" }));
    fireEvent.click(within(panel).getByRole("button", { name: "Hesapla" }));
    expect(await within(panel).findByText("Toplam")).toBeInTheDocument();
    expect(urls.at(-1)).toBe("/api/curtail/dryrun?day=2026-06-15&days=7&auto_only=true");
    expect(within(panel).getByText("GES01").closest("tr")).toHaveTextContent("5,0");
    expect(within(panel).queryByText("GES02")).toBeNull();
    expect(within(panel).getByText(/1,5 kWh fiyatı olmayan/)).toBeInTheDocument();
    expect(within(panel).getByText(/GES03/)).toBeInTheDocument();
  });
});
