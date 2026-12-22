import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { UsersPage } from "./UsersPage";

let role = "admin";
let calls: { url: string; method: string; body: unknown }[] = [];
let failRole = false;
const base = { org_id: "demo", name: "", totp_enabled: false, active: true };
const me = () => ({ ...base, id: 1, email: "admin@demo.io", role });
const op = { ...base, id: 2, email: "op@demo.io", role: "operator", totp_enabled: true };
const old = { ...base, id: 3, email: "old@demo.io", role: "viewer", active: false };

function renderPage() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <UsersPage />
    </QueryClientProvider>,
  );
}
const row = async (email: string) => (await screen.findByText(email)).closest("tr") as HTMLElement;

describe("UsersPage", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    role = "admin";
    calls = [];
    failRole = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        const json = (d: unknown, status = 200) => new Response(JSON.stringify(d), { status });
        if (url === "/api/auth/me") return json(me());
        if (url === "/api/users" && method === "POST") return json({ ...base, id: 9, ...body, temporary_password: "abcde-fghjk-mnpqr" }, 201);
        if (url === "/api/users") return json([me(), op, old]);
        if (url.endsWith("/password/reset")) return json({ temporary_password: "zzzzz-yyyyy-xxxxx" });
        if (url.endsWith("/role") && failRole) return json({ error: { code: "conflict", message: "olmaz" } }, 409);
        return json(op);
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("lists users and offers no action on oneself", async () => {
    renderPage();
    const self = await row("admin@demo.io");
    expect(within(self).queryByRole("button")).toBeNull();
    expect(within(self).queryByRole("combobox")).toBeNull();
    expect(within(await row("op@demo.io")).getByRole("button", { name: "2FA sıfırla" })).toBeInTheDocument();
    const inactive = await row("old@demo.io");
    expect(inactive).toHaveTextContent("Devre dışı");
    expect(within(inactive).getAllByRole("button").map((b) => b.textContent)).toEqual(["Etkinleştir"]);
  });

  it("adds a user and shows the temporary password until it is dismissed", async () => {
    renderPage();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-posta"), "new@demo.io");
    await user.click(screen.getByRole("button", { name: "Ekle" }));
    expect(await screen.findByText("abcde-fghjk-mnpqr")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ email: "new@demo.io", name: "", role: "viewer" });
    await user.click(screen.getByRole("button", { name: "İlettim, gizle" }));
    expect(screen.queryByText("abcde-fghjk-mnpqr")).toBeNull();
  });

  it("resets a password only after confirmation", async () => {
    renderPage();
    const user = userEvent.setup();
    await user.click(within(await row("op@demo.io")).getByRole("button", { name: "Şifre sıfırla" }));
    const box = screen.getByRole("dialog");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await user.click(within(box).getByRole("button", { name: "Şifre sıfırla" }));
    expect(await screen.findByText("zzzzz-yyyyy-xxxxx")).toBeInTheDocument();
    expect(calls.some((c) => c.url === "/api/users/2/password/reset")).toBe(true);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows why a role change was refused", async () => {
    failRole = true;
    renderPage();
    const user = userEvent.setup();
    await user.selectOptions(within(await row("op@demo.io")).getByRole("combobox"), "admin");
    const box = screen.getByRole("dialog");
    expect(box).toHaveTextContent("Operatör → Yönetici");
    expect(calls.some((c) => c.method === "PUT")).toBe(false); // nothing before the confirmation
    await user.click(within(box).getByRole("button", { name: "Rolü değiştir" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("olmaz");
    await waitFor(() => expect(calls.some((c) => c.url === "/api/users/2/role")).toBe(true));
  });

  it("is for admins only", async () => {
    role = "operator";
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("yalnız yöneticiler");
    await waitFor(() => expect(calls.some((c) => c.url === "/api/auth/me")).toBe(true));
    expect(calls.some((c) => c.url === "/api/users")).toBe(false);
  });
});
