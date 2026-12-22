import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { NotifyPage, type NotifyRule, recipients } from "./NotifyPage";

let role = "admin";
let conflict = false;
let calls: { url: string; method: string; body: unknown }[] = [];
const ops: NotifyRule = { name: "ops", channel: "telegram", to: ["-100"], min_severity: "warning", sites: [], hours: null, on_clear: true, summary: true, escalate_after_min: null };
const mail: NotifyRule = { ...ops, name: "mgr", channel: "email", to: ["m@x.io"], min_severity: "critical", sites: ["GES01"], hours: "07:00-22:00" };
const POLICY = { version: 3, rules: [ops, mail], quiet_hours: "22:00-07:00", quiet_min_severity: "critical", summary_at: "08:00", source: "file", channels: { telegram: true, email: false } };

function renderPage() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <NotifyPage />
    </QueryClientProvider>,
  );
}
const puts = () => calls.filter((c) => c.method === "PUT").map((c) => c.body as typeof POLICY);
const row = async (name: string) => (await screen.findByText(name)).closest("li") as HTMLElement;

describe("NotifyPage", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    role = "admin";
    conflict = false;
    calls = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        const json = (d: unknown, status = 200) => new Response(JSON.stringify(d), { status });
        if (url === "/api/auth/me") return json({ id: 1, org_id: "demo", email: "a@demo.io", name: "", role });
        if (url === "/api/sites") return json([{ id: 1, code: "GES01", name: "Saha 1" }, { id: 2, code: "GES02", name: "Saha 2" }]);
        if (url === "/api/org/notify/test") return json([{ to: "-100", ok: false, error: "telegram 400: chat not found" }]);
        if (method === "PUT") return conflict ? json({ error: { code: "conflict", message: "bu arada değişti" } }, 409) : json({ ...POLICY, ...body, version: 4, source: "web" });
        return json(POLICY);
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("describes the rules and warns about a channel that is not set up", async () => {
    renderPage();
    expect(await row("mgr")).toHaveTextContent("E-posta: m@x.ioYalnız Kritik · GES01 · 07:00-22:00 · kapanınca da · günlük özet");
    expect(screen.getByRole("status")).toHaveTextContent("E-posta sunucuda ayarlı değil");
    expect(within(await row("mgr")).getByRole("button", { name: "Deneme gönder" })).toBeDisabled();
    expect(screen.getByText(/fleet.yaml dosyasından/)).toBeInTheDocument();
  });

  it("adds an escalation rule on top of the saved version", async () => {
    renderPage();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Yeni kural" }));
    const general = screen.getByRole("form", { name: "Sessiz saatler ve günlük özet" });
    await user.click(within(general).getByLabelText("Özet gönder"));
    await user.click(within(general).getByRole("button", { name: "Kaydet" }));
    await vi.waitFor(() => expect(puts().length).toBe(1)); // the open rule form stays
    const form = screen.getByRole("form", { name: "Bildirim kuralı" });
    await user.type(within(form).getByLabelText("Ad"), "ops");
    expect(within(form).getByText("Bu adda bir kural var.")).toBeInTheDocument();
    await user.type(within(form).getByLabelText(/^Ad/), "-gece");
    await user.type(within(form).getByLabelText(/^Alıcılar/), "42, 43 42");
    await user.click(await within(form).findByLabelText("GES02"));
    await user.click(within(form).getByLabelText(/^Eskalasyon/));
    fireEvent.change(within(form).getByLabelText(/Onay bekleme/), { target: { value: "15" } });
    await user.click(within(form).getByRole("button", { name: "Kaydet" }));
    await vi.waitFor(() => expect(screen.queryByRole("form", { name: "Bildirim kuralı" })).toBeNull());
    expect(puts()[1]).toMatchObject({ version: 4, quiet_hours: "22:00-07:00", rules: [ops, mail, { name: "ops-gece", to: ["42", "43"], sites: ["GES02"], escalate_after_min: 15 }] });
    expect(await row("ops-gece")).toHaveTextContent("15 dk onaylanmazsa");
  });

  it("deletes a rule only after confirmation and shows a conflict", async () => {
    conflict = true;
    renderPage();
    const user = userEvent.setup();
    await user.click(within(await row("mgr")).getByRole("button", { name: "Sil" }));
    expect(puts()).toEqual([]);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Kuralı sil" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("bu arada değişti");
    expect(puts()[0]?.rules.map((r) => r.name)).toEqual(["ops"]);
    expect(await row("mgr")).toBeInTheDocument();
  });

  it("turns quiet hours and the summary off", async () => {
    renderPage();
    const form = await screen.findByRole("form", { name: "Sessiz saatler ve günlük özet" });
    const user = userEvent.setup();
    expect(within(form).getByRole("button", { name: "Kaydet" })).toBeDisabled();
    await user.click(within(form).getByLabelText("Kapalı"));
    await user.click(within(form).getByLabelText("Özet gönder"));
    await user.click(within(form).getByRole("button", { name: "Kaydet" }));
    await vi.waitFor(() => expect(puts()[0]).toMatchObject({ quiet_hours: null, summary_at: null, rules: [ops, mail] }));
  });

  it("shows why a test message failed", async () => {
    renderPage();
    await userEvent.setup().click(within(await row("ops")).getByRole("button", { name: "Deneme gönder" }));
    expect(await screen.findByText(/chat not found/)).toBeInTheDocument();
    expect(recipients(" a@x.io;b@x.io\n a@x.io ")).toEqual(["a@x.io", "b@x.io"]);
  });

  it("is for admins only", async () => {
    role = "operator";
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("yalnız yöneticiler");
    expect(calls.some((c) => c.url === "/api/org/notify")).toBe(false);
  });
});
