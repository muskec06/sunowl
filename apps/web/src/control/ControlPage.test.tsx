import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { ControlPage } from "./ControlPage";

const DEVICES = [11, 12, 13].map((n) => ({
  id: n,
  site_id: 1,
  gateway: "GES01-GW1",
  name: `GES01-INV${n}`,
  slave_id: n,
  profile: "abb_trio_gt05",
  tags: [n === 13 ? "string2" : "string1"],
  nominal_kw: 27.6,
  enabled: true,
  status: "online",
  last_seen: null,
}));

function cmd(over: Record<string, unknown>) {
  return {
    id: 7,
    created_at: "2026-06-21T07:00:00Z",
    updated_at: "2026-06-21T07:00:00Z",
    requested_by: "op@demo.io",
    site_id: 1,
    device_id: null,
    cmd_type: "set_power",
    target: { site_id: 1 },
    mode: "dynamic",
    params: { pct: 30 },
    status: "requested",
    approval_required: true,
    approved_by: null,
    approved_at: null,
    expires_at: null,
    attempts: 0,
    result: null,
    scope: { sites: ["GES01"], devices: 3, nominal_kw: 82.8, names: [] },
    ...over,
  };
}

let role = "operator";
let locked: string[] = [];
let failing: string[] = [];
let curtailed: Record<string, unknown>[] | null = null;
let calls: { method: string; url: string; body: unknown }[] = [];
let tracked: Record<string, unknown>[] = [];
let pending: Record<string, unknown>[] = [];

function respond(method: string, url: string): [number, unknown] {
  if (url === "/api/auth/me") return [200, { id: 1, org_id: "demo", email: `${role}@demo.io`, name: "", role }];
  if (url === "/api/sites")
    return [200, [{ id: 1, code: "GES01", name: "Saha 1", tz: "Europe/Istanbul", installed_kw: 82.8, curtail_mode: "dynamic", locked_gateways: locked }]];
  if (url === "/api/sites/1/devices") return [200, DEVICES];
  if (url.startsWith("/api/curtailments"))
    return [200, curtailed ?? [{ device_id: 11, device: "GES01-INV11", site_id: 1, command_id: 3, mode: "dynamic", pct: 40,
      set_at: "2026-06-21T06:00:00Z", refreshed_at: "2026-06-21T06:59:00Z", until: null, failures: 0, last_error: null }]];
  if (url === "/api/commands?status=requested&limit=50") return [200, { items: pending, next_before_id: null }];
  if (url.startsWith("/api/commands?")) return [200, { items: [cmd({ id: 3, status: "verified" })], next_before_id: null }];
  if (method === "POST" && url === "/api/commands/preview")
    return [200, { devices: 3, nominal_kw: 82.8, sites: [{ id: 1, code: "GES01" }], needs_approval: true, mode: "dynamic", limit_kw: 24.8 }];
  if (method === "POST" && url === "/api/commands") return [201, cmd({})];
  if (method === "POST" && url === "/api/commands/5/approve") return [200, cmd({ id: 5, status: "approved" })];
  if (url === "/api/commands/7") return [200, tracked.length > 1 ? tracked.shift() : tracked[0]];
  if (url === "/api/commands/5") return [200, cmd({ id: 5, status: "approved" })];
  return [404, { error: { code: "not_found", message: url } }];
}

function renderPage() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ControlPage />
    </QueryClientProvider>,
  );
}

describe("ControlPage", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    calls = [];
    pending = [];
    locked = [];
    failing = [];
    tracked = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        if (failing.some((f) => url.startsWith(f))) return new Response("{}", { status: 500 });
        const [status, body] = respond(method, url);
        return new Response(JSON.stringify(body), { status });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("previews, confirms and follows a site-wide limit per inverter", async () => {
    role = "operator";
    tracked = [
      cmd({ status: "sent" }),
      cmd({
        status: "partial",
        result: {
          ok: 2,
          failed: 1,
          devices: {
            "11": { ok: true, attempts: 1, broadcast: true },
            "12": { ok: false, attempts: 3, error: "ModbusException: no response" },
            "13": { ok: true, attempts: 1, broadcast: true },
          },
        },
      }),
    ];
    renderPage();
    const form = await screen.findByRole("region", { name: "Yeni komut" });
    fireEvent.click(within(form).getByRole("button", { name: "Düşük %30" }));
    expect(within(form).getByRole("button", { name: "Düşük %30" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(within(form).getByRole("button", { name: "Gözden geçir" }));

    const dialog = await within(form).findByRole("dialog", { name: "Komutu onayla" });
    expect(dialog).toHaveTextContent("3 inverter etkilenecek (82,8 kW nominal; GES01)");
    expect(dialog).toHaveTextContent("Toplam güç tavanı: 24,8 kW");
    expect(dialog).toHaveTextContent("ikinci bir yöneticinin onayını");
    fireEvent.click(within(dialog).getByRole("button", { name: "Gönder" }));

    const progress = screen.getByRole("region", { name: "İlerleme" });
    expect(await within(progress).findByText("Gönderildi")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST" && c.url === "/api/commands")?.body).toEqual({
      cmd_type: "set_power",
      target: { site_id: 1 },
      pct: 30,
      mode: "dynamic",
    });
    expect(await within(progress).findByText("Kısmen", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(progress).toHaveTextContent("2 başarılı, 1 başarısız");
    const items = within(progress).getAllByRole("listitem");
    expect(items.map((li) => li.getAttribute("data-ok"))).toEqual(["true", "false", "true"]);
    expect(items[1]).toHaveTextContent("GES01-INV12 — ModbusException: no response");

    expect(screen.getByRole("region", { name: "Aktif kısıtlamalar" })).toHaveTextContent("GES01-INV11");
    expect(await within(screen.getByRole("region", { name: "Komut geçmişi" })).findByText("Doğrulandı")).toBeInTheDocument();
  });

  it("targets picked inverters with a custom percent and permanent mode", async () => {
    role = "operator";
    renderPage();
    const form = await screen.findByRole("region", { name: "Yeni komut" });
    fireEvent.click(within(form).getByRole("radio", { name: "İnverterler" }));
    const review = within(form).getByRole("button", { name: "Gözden geçir" });
    expect(review).toBeDisabled(); // nothing picked yet
    fireEvent.click(await within(form).findByRole("checkbox", { name: "GES01-INV12" }));
    fireEvent.change(within(form).getByRole("spinbutton"), { target: { value: "45" } });
    fireEvent.click(within(form).getByRole("radio", { name: "Kalıcı" }));
    fireEvent.click(review);
    await within(form).findByRole("dialog");
    expect(calls.find((c) => c.url === "/api/commands/preview")?.body).toEqual({
      cmd_type: "set_power",
      target: { devices: [12] },
      pct: 45,
      mode: "permanent",
    });
  });

  it("limits a tag to the selected site", async () => {
    role = "admin";
    pending = [
      cmd({ id: 5, target: { site_id: 1, tag: "string1" }, scope: { sites: ["GES01"], devices: 2, nominal_kw: 55.2, names: [] } }),
    ];
    renderPage();
    const form = await screen.findByRole("region", { name: "Yeni komut" });
    fireEvent.click(within(form).getByRole("radio", { name: "Etiket" }));
    await within(form).findByRole("option", { name: "string1" });
    fireEvent.change(within(form).getByRole("combobox", { name: "Etiket" }), { target: { value: "string1" } });
    fireEvent.click(within(form).getByRole("button", { name: "Gözden geçir" }));
    await within(form).findByRole("dialog");
    expect(calls.find((c) => c.url === "/api/commands/preview")?.body).toMatchObject({ target: { site_id: 1, tag: "string1" } });
    expect(await screen.findByText("Güç limiti %30 → GES01 · Etiket: string1")).toBeInTheDocument();
  });

  it("moves the focus into the confirmation and closes it with Escape", async () => {
    role = "operator";
    renderPage();
    const form = await screen.findByRole("region", { name: "Yeni komut" });
    const review = within(form).getByRole("button", { name: "Gözden geçir" });
    review.focus();
    fireEvent.click(review);
    const box = await within(form).findByRole("dialog");
    expect(box).toHaveFocus(); // the box itself: Enter must not send
    fireEvent.keyDown(box, { key: "Escape" });
    expect(within(form).queryByRole("dialog")).toBeNull();
    expect(review).toHaveFocus();
    expect(calls.some((c) => c.method === "POST" && c.url === "/api/commands")).toBe(false);
  });

  it("groups equal limits and keeps failing ones apart", async () => {
    const row = (n: number, over = {}) => ({ device_id: n, device: `INV${n}`, site_id: 1, command_id: 3, mode: "dynamic", pct: 30,
      set_at: "2026-06-21T06:00:00Z", refreshed_at: `2026-06-21T06:5${n}:00Z`, until: null, failures: 0, last_error: null, ...over });
    curtailed = [row(1), row(2), row(3, { failures: 2 }), row(4, { pct: 60 })];
    renderPage();
    const box = await screen.findByRole("region", { name: "Aktif kısıtlamalar" });
    const group = await within(box).findByRole("button", { name: /2 inverter/ });
    expect(within(box).getAllByRole("row").slice(1).map((r) => r.textContent?.slice(0, 7))).toEqual(["▸ 2 inv", "INV3%30", "INV4%60"]);
    expect(group.closest("tr")).toHaveTextContent("09:51"); // the oldest refresh of the group
    fireEvent.click(group);
    expect(within(box).getByText("INV2")).toBeInTheDocument();
    curtailed = null;
  });

  it("is read-only for viewers", async () => {
    role = "viewer";
    renderPage();
    expect(await screen.findByText(/operatör yetkisi gerekli/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Yeni komut" })).toBeNull();
  });

  it("lets an admin approve someone else's pending command", async () => {
    role = "admin";
    pending = [
      cmd({
        id: 5,
        site_id: 6,
        target: { site_id: 6 },
        params: { pct: 60, reason: "EDAŞ talebi" },
        scope: { sites: ["GES06"], devices: 35, nominal_kw: 966, names: [] },
      }),
    ];
    renderPage();
    const box = await screen.findByRole("region", { name: "Onay bekleyen komutlar" });
    expect(box).toHaveTextContent("Güç limiti %60 → GES06 · tüm saha · op@demo.io");
    fireEvent.click(within(box).getByRole("button", { name: "Onayla" }));
    // the first click only shows what is about to happen; the page's site selector (GES01) does not matter
    const confirm = within(box).getByRole("group", { name: "#5 komutunu onayla" });
    expect(confirm).toHaveTextContent("35 inverter etkilenecek (966,0 kW nominal; GES06)");
    expect(confirm).toHaveTextContent("Toplam güç tavanı: 579,6 kW");
    expect(confirm).toHaveTextContent("Gerekçe: EDAŞ talebi");
    expect(calls.some((c) => c.url === "/api/commands/5/approve")).toBe(false);
    fireEvent.keyDown(confirm, { key: "Escape" });
    expect(within(box).getByRole("button", { name: "Onayla" })).toHaveFocus();
    fireEvent.click(within(box).getByRole("button", { name: "Onayla" }));
    fireEvent.click(within(box).getByRole("button", { name: "GES06 için onayla" }));
    await vi.waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url === "/api/commands/5/approve")).toBe(true));
  });
  it("does not hide pending approvals or limits when their request fails", async () => {
    role = "admin";
    failing = ["/api/commands?", "/api/curtailments"];
    renderPage();
    expect(await screen.findByText(/Veri alınamadı.*\(Onay bekleyen komutlar\)/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText("Bu veri alınamadı.")).toHaveLength(2)); // limits load after the site list
    expect(screen.queryByText("Aktif kısıtlama yok")).toBeNull();
  });

  it("shows the write-lock notice for locked gateways", async () => {
    locked = ["GES01-GW1"];
    renderPage();
    expect(await screen.findByText(/Yazma kilitli: GES01-GW1/)).toBeInTheDocument();
  });

  it("sends a power factor / reactive setting with the documented sign", async () => {
    role = "operator";
    tracked = [cmd({ cmd_type: "set_power_factor", mode: "permanent", params: { pf: -0.95 } })];
    renderPage();
    const form = await screen.findByRole("region", { name: "Yeni komut" });
    fireEvent.change(within(form).getByRole("combobox", { name: "Komut" }), { target: { value: "set_power_factor" } });
    fireEvent.change(within(form).getByRole("spinbutton", { name: "Güç faktörü cos φ (0,80–1)" }), { target: { value: "0.95" } });
    expect(within(form).getByRole("radio", { name: "kapasitif" })).toBeChecked();
    fireEvent.click(within(form).getByRole("button", { name: "Gözden geçir" }));
    const dialog = await within(form).findByRole("dialog", { name: "Komutu onayla" });
    expect(dialog).toHaveTextContent("Güç faktörü (cos φ) ayarla · cos φ 0,95 (kapasitif)");
    fireEvent.click(within(dialog).getByRole("button", { name: "Gönder" }));
    await within(screen.getByRole("region", { name: "İlerleme" })).findByText(/cos φ 0,95 \(kapasitif\)/);
    const posts = calls.filter((c) => c.method === "POST" && c.url === "/api/commands/preview");
    expect(posts[0]?.body).toEqual({ cmd_type: "set_power_factor", target: { site_id: 1 }, pf: -0.95 });

    fireEvent.change(within(form).getByRole("combobox", { name: "Komut" }), { target: { value: "set_reactive" } });
    fireEvent.change(within(form).getByRole("spinbutton", { name: "Reaktif güç Q (% anma gücü, 0–80)" }), { target: { value: "20" } });
    fireEvent.click(within(form).getByRole("radio", { name: "endüktif" }));
    fireEvent.click(within(form).getByRole("button", { name: "Gözden geçir" }));
    await within(form).findByRole("dialog", { name: "Komutu onayla" });
    const last = calls.filter((c) => c.url === "/api/commands/preview").at(-1);
    expect(last?.body).toEqual({ cmd_type: "set_reactive", target: { site_id: 1 }, q_pct: 20 });

    fireEvent.change(within(form).getByRole("spinbutton", { name: "Reaktif güç Q (% anma gücü, 0–80)" }), { target: { value: "90" } });
    expect(within(form).getByRole("button", { name: "Gözden geçir" })).toBeDisabled();
  });
});

