import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { makeRouter } from "./router";

const USER = { id: 1, org_id: "demo", email: "a@demo.io", name: "", role: "admin" };
const json = (status: number, body: unknown) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status });
const unauthorized = () => json(401, { error: { code: "unauthorized", message: "no" } });

function renderApp(path = "/") {
  const router = makeRouter(createMemoryHistory({ initialEntries: [path] }));
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

describe("app shell", () => {
  let loggedIn = false;
  beforeEach(async () => {
    loggedIn = false;
    await i18n.changeLanguage("tr");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (fullUrl: string, init?: RequestInit) => {
        expect(fullUrl.startsWith("/api/")).toBe(true);
        const url = fullUrl.slice(4);
        if (url === "/auth/login") {
          const body = JSON.parse(String(init?.body)) as { password: string };
          if (body.password !== "correct-horse-1") return unauthorized();
          loggedIn = true;
          return json(200, USER);
        }
        if (url === "/auth/logout") {
          loggedIn = false;
          return json(204, null);
        }
        if (url === "/auth/me") return loggedIn ? json(200, USER) : unauthorized();
        if (url === "/license/status" && loggedIn)
          return json(200, { state: "unenforced", writes_allowed: true, problems: [], warnings: [], grace_until: null, days_left: null });
        return unauthorized(); // /auth/refresh etc.
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("redirects to login, rejects a bad password, signs in, switches language and signs out", async () => {
    const router = renderApp("/sites");
    const user = userEvent.setup();
    await screen.findByRole("heading", { name: "Giriş yap" });
    expect(router.state.location.pathname).toBe("/login");

    await user.type(screen.getByLabelText("E-posta"), "a@demo.io");
    await user.type(screen.getByLabelText("Şifre"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Giriş" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("E-posta veya şifre hatalı");

    await user.clear(screen.getByLabelText("Şifre"));
    await user.type(screen.getByLabelText("Şifre"), "correct-horse-1");
    await user.click(screen.getByRole("button", { name: "Giriş" }));
    const nav = await screen.findByRole("navigation", { name: "main" });
    expect(nav).toHaveTextContent("Sahalar");
    expect(nav).toHaveTextContent("Yönetici");

    await user.click(screen.getByRole("button", { name: "Açık tema" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(screen.getByRole("button", { name: "Koyu tema" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(await screen.findByRole("link", { name: "Sites" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Türkçe" }));

    await user.click(screen.getByRole("button", { name: "Çıkış" }));
    await screen.findByRole("heading", { name: "Giriş yap" });
  });

  it("keeps the menu on unknown addresses and opens it on phones", async () => {
    loggedIn = true;
    const router = renderApp("/nope/there");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { name: "Sayfa bulunamadı" })).toBeInTheDocument();
    expect(document.title).toBe("Sayfa bulunamadı · SunOwl");
    const menu = screen.getByRole("button", { name: "Menü" });
    expect(menu).toHaveAttribute("aria-expanded", "false");
    await user.click(menu);
    expect(menu).toHaveAttribute("aria-expanded", "true");
    await user.click(screen.getByRole("link", { name: "Ayarlar" }));
    expect(router.state.location.pathname).toBe("/settings");
    expect(document.title).toBe("Ayarlar · SunOwl");
    expect(menu).toHaveAttribute("aria-expanded", "false");
    await router.navigate({ to: "/sites/$siteId", params: { siteId: "abc" } });
    expect(await screen.findByRole("heading", { name: "Sayfa bulunamadı" })).toBeInTheDocument();
  });

  it("asks for the second factor when the account has 2FA, and sends a setup-pending user to settings", async () => {
    let step: "none" | "challenge" | "in" = "none";
    let me: object = USER;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (fullUrl: string, init?: RequestInit) => {
        const url = fullUrl.slice(4);
        if (url === "/auth/login") {
          step = "challenge";
          return json(202, { mfa_required: true, mfa_token: "tok" });
        }
        if (url === "/auth/login/2fa") {
          const body = JSON.parse(String(init?.body)) as { mfa_token: string; code: string };
          expect(body.mfa_token).toBe("tok");
          if (body.code !== "123456") return json(401, { error: { code: "unauthorized", message: "x" } });
          step = "in";
          me = { ...USER, role: "operator", mfa_setup_required: true };
          return json(200, me);
        }
        if (url === "/auth/me") return step === "in" ? json(200, me) : unauthorized();
        if (url === "/auth/2fa/setup") return json(200, { secret: "ABC", otpauth_uri: "otpauth://totp/SunOwl:a?secret=ABC" });
        return unauthorized();
      }),
    );
    const router = renderApp("/login");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-posta"), "a@demo.io");
    await user.type(screen.getByLabelText("Şifre"), "correct-horse-1");
    await user.click(screen.getByRole("button", { name: "Giriş" }));
    await screen.findByRole("heading", { name: "İki adımlı doğrulama" });
    await user.type(screen.getByLabelText("Doğrulama kodu"), "000000");
    await user.click(screen.getByRole("button", { name: "Doğrula" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Kod hatalı");
    await user.clear(screen.getByLabelText("Doğrulama kodu"));
    await user.type(screen.getByLabelText("Doğrulama kodu"), "123456");
    await user.click(screen.getByRole("button", { name: "Doğrula" }));
    // the org requires 2FA for operators and this one has none yet: settings, with a notice
    expect(await screen.findByRole("status")).toHaveTextContent("zorunlu");
    expect(router.state.location.pathname).toBe("/settings");
    await user.click(screen.getByRole("link", { name: "Sahalar" }));
    expect(router.state.location.pathname).toBe("/settings");
  });
});
