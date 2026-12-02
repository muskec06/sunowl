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
});
