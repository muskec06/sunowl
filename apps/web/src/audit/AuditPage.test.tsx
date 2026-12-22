import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { AuditPage, auditQuery } from "./AuditPage";
import { actionText, detailText, targetText } from "./describe";

let role = "admin";
let urls: string[] = [];

function item(id: number) {
  return {
    id,
    ts: "2026-06-21T07:00:00Z",
    actor: "a@demo.io",
    action: id % 2 ? "command.approved" : "auth.login",
    target: id % 2 ? `command:${id}` : null,
    data: id % 2 ? { from: "requested", to: "approved" } : { ip: "10.0.0.1" },
  };
}

function renderPage() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AuditPage />
    </QueryClientProvider>,
  );
}

describe("AuditPage", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    urls = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        urls.push(url);
        if (url === "/api/sites") return new Response(JSON.stringify([{ id: 6, code: "GES06", name: "Saha 6" }]));
        if (url === "/api/auth/me")
          return new Response(JSON.stringify({ id: 1, org_id: "demo", email: "a@demo.io", name: "", role }));
        const before = new URL(url, "http://x").searchParams.get("before_id");
        const body = before ? { items: [item(1)], next_before_id: null } : { items: [item(3), item(2)], next_before_id: 2 };
        return new Response(JSON.stringify(body));
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("lists, filters, pages and links the CSV", async () => {
    role = "admin";
    renderPage();
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(within(table).getByText("Komut #3")).toBeInTheDocument();
    expect(within(table).getByText("Onay bekliyor → Onaylandı")).toBeInTheDocument();
    expect(within(table).getByText("Komut onaylandı")).toHaveAttribute("title", "command.approved"); // raw code stays reachable
    expect(within(table).getByText("Oturum açıldı")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Daha fazla" }));
    expect(await within(table).findByText("Komut #1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Daha fazla" })).toBeNull();

    fireEvent.change(screen.getByRole("combobox", { name: "İşlem" }), { target: { value: "command." } });
    fireEvent.change(screen.getByRole("textbox", { name: "Kim" }), { target: { value: "a@demo" } });
    await vi.waitFor(() => expect(urls.at(-1)).toBe("/api/audit?actor=a%40demo&action=command.&limit=100"));
    expect(screen.getByRole("link", { name: "CSV indir" })).toHaveAttribute(
      "href",
      "/api/audit.csv?actor=a%40demo&action=command.",
    );
  });

  it("describes entries in the UI language and keeps unknown codes as they are", () => {
    const exists = (k: string) => i18n.exists(k);
    const site = (id: number) => (id === 6 ? "GES06" : undefined);
    const text = (d: Record<string, unknown>) => detailText(d, i18n.t, "tr", exists, site);
    expect(text({ to: "requested", mode: "dynamic", type: "set_power", params: { pct: 60, reason: "EDAŞ" }, target: { site_id: 6 } })).toBe(
      "Güç limiti %60 · GES06 · tüm saha · Dinamik (yazılım durursa kalkar) · Gerekçe: EDAŞ",
    );
    expect(text({ from: "sent", to: "verified", ok: 35, failed: 0 })).toBe("Gönderildi → Doğrulandı · başarılı: 35 · başarısız: 0");
    expect(text({ target: { site_id: 6, tag: "string1" } })).toBe("GES06 · Etiket: string1");
    expect(text({ foo: { a: 1 } })).toBe('foo: {"a":1}');
    expect(actionText("new.thing", i18n.t, exists)).toBe("new.thing");
    expect(targetText("gadget:4", i18n.t, exists)).toBe("gadget:4");
  });

  it("is admin only", async () => {
    role = "operator";
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("yalnız yöneticiler");
    expect(urls.some((u) => u.startsWith("/api/audit"))).toBe(false);
  });

  it("builds local-day bounds", () => {
    const q = auditQuery({ actor: "", action: "", target: "", from: "2026-06-21", to: "2026-06-21" });
    expect(q.get("from")).toBe("2026-06-20T21:00:00.000Z"); // 00:00 Europe/Istanbul
    expect(q.get("to")).toBe("2026-06-21T21:00:00.000Z");
  });
});
