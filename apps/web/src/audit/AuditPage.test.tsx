import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { AuditPage, auditQuery } from "./AuditPage";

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
    expect(within(table).getByText("command:3")).toBeInTheDocument();
    expect(within(table).getByText("from=requested · to=approved")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Daha fazla" }));
    expect(await within(table).findByText("command:1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Daha fazla" })).toBeNull();

    fireEvent.change(screen.getByRole("combobox", { name: "İşlem" }), { target: { value: "command." } });
    fireEvent.change(screen.getByRole("textbox", { name: "Kim" }), { target: { value: "a@demo" } });
    await vi.waitFor(() => expect(urls.at(-1)).toBe("/api/audit?actor=a%40demo&action=command.&limit=100"));
    expect(screen.getByRole("link", { name: "CSV indir" })).toHaveAttribute(
      "href",
      "/api/audit.csv?actor=a%40demo&action=command.",
    );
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
