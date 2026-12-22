import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { User } from "../api/types";
import { ME_KEY } from "../auth/useAuth";
import i18n from "../i18n";
import { QrCode, SettingsPage } from "./SettingsPage";

const ADMIN: User = { id: 1, org_id: "demo", email: "a@demo.io", name: "", role: "admin", totp_enabled: false };
const ORG = {
  id: "demo",
  name: "Demo",
  active: true,
  require_2fa: false,
  sites: { used: 10, max: 12 },
  devices: { used: 350, max: null },
  users: { used: 3, max: 5 },
};
const json = (status: number, body: unknown) => new Response(status === 204 ? null : JSON.stringify(body), { status });

function renderPage(me: User) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(ME_KEY, me);
  render(
    <QueryClientProvider client={qc}>
      <SettingsPage />
    </QueryClientProvider>,
  );
  return qc;
}

describe("settings: 2FA", () => {
  let calls: { url: string; body: unknown }[] = [];
  let me: User = ADMIN;
  beforeEach(async () => {
    calls = [];
    me = ADMIN;
    await i18n.changeLanguage("tr");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (fullUrl: string, init?: RequestInit) => {
        const url = fullUrl.slice(4);
        const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : undefined;
        calls.push({ url, body });
        if (url === "/org") return json(200, ORG);
        if (url === "/license/status") return json(200, { state: "unenforced", writes_allowed: true, problems: [], warnings: [], grace_until: null, days_left: null, usage_mwp: 0.06, license: null, error: null });
        if (url === "/auth/me") return json(200, me);
        if (url === "/auth/2fa/setup") return json(200, { secret: "JBSWY3DPEHPK3PXP", otpauth_uri: "otpauth://totp/SunOwl:a?secret=JBSWY3DPEHPK3PXP" });
        if (url === "/auth/2fa/enable") {
          if ((body as { code: string }).code !== "123456")
            return json(401, { error: { code: "unauthorized", message: "doğrulama kodu hatalı" } });
          me = { ...ADMIN, totp_enabled: true };
          return json(200, { backup_codes: ["aaaaa-bbbbb", "ccccc-ddddd"] });
        }
        if (url === "/auth/password")
          return (body as { current: string }).current === "temp-1"
            ? json(200, { ...ADMIN, role: "operator", password_change_required: false })
            : json(403, { error: { code: "forbidden", message: "şifre hatalı" } });
        if (url === "/org/security") return json(200, { ...ORG, require_2fa: (body as { require_2fa: boolean }).require_2fa });
        return json(404, { error: { code: "not_found", message: "x" } });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("renders a scannable-size QR from the otpauth URI", () => {
    render(<QrCode text="otpauth://totp/SunOwl:a@b.io?secret=JBSWY3DPEHPK3PXP&issuer=SunOwl" />);
    const svg = screen.getByRole("img", { name: "QR" });
    const n = Number(svg.getAttribute("viewBox")?.split(" ")[2]);
    expect(n).toBeGreaterThanOrEqual(25); // version >= 2 plus quiet zone
    expect(svg.querySelector("path")?.getAttribute("d")?.length).toBeGreaterThan(100);
  });

  it("enrols: QR + key, wrong then right code, shows backup codes once", async () => {
    renderPage(ADMIN);
    const user = userEvent.setup();
    expect(await screen.findByText("Kapalı")).toBeInTheDocument();
    // org limits are visible to admins; requiring 2FA needs the admin's own 2FA first
    expect(await screen.findByText("10 / 12")).toBeInTheDocument();
    expect(screen.getByText("350 / sınırsız")).toBeInTheDocument();
    expect(screen.getByRole("checkbox")).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Etkinleştir" }));
    expect(await screen.findByRole("img", { name: "QR" })).toBeInTheDocument();
    expect(screen.getByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Doğrulama kodu"), "000000");
    await user.click(screen.getByRole("button", { name: "Onayla ve aç" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("hatalı");
    await user.clear(screen.getByLabelText("Doğrulama kodu"));
    await user.type(screen.getByLabelText("Doğrulama kodu"), "123456");
    await user.click(screen.getByRole("button", { name: "Onayla ve aç" }));
    const box = await screen.findByLabelText("Yedek kodlar");
    expect(within(box).getByText("aaaaa-bbbbb")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Kaydettim" }));
    expect(await screen.findByText("Açık")).toBeInTheDocument();
    expect(screen.queryByText("aaaaa-bbbbb")).not.toBeInTheDocument();
    // now the admin may require 2FA org-wide
    const box2 = await screen.findByRole("checkbox");
    await vi.waitFor(() => expect(box2).not.toBeDisabled());
    await user.click(box2);
    await vi.waitFor(() => expect(screen.getByRole("checkbox")).toBeChecked());
    expect(calls.find((c) => c.url === "/org/security")?.body).toEqual({ require_2fa: true });
  });

  it("changes the password and reports a wrong current one", async () => {
    renderPage({ ...ADMIN, role: "operator", password_change_required: true });
    const user = userEvent.setup();
    expect(screen.getByRole("status")).toHaveTextContent("Geçici şifreyle giriş yaptınız");
    expect(screen.queryByText(/İki adımlı/)).toBeNull(); // first the password
    const save = screen.getByRole("button", { name: "Şifreyi değiştir" });
    await user.type(screen.getByLabelText("Mevcut şifre"), "wrong");
    await user.type(screen.getByLabelText("Yeni şifre"), "battery-staple-2");
    await user.type(screen.getByLabelText("Yeni şifre (tekrar)"), "battery-staple");
    expect(screen.getByText("Yeni şifreler aynı değil")).toBeInTheDocument();
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText("Yeni şifre (tekrar)"), "-2");
    await user.click(save);
    expect(await screen.findByRole("alert")).toHaveTextContent("şifre hatalı");
    await user.clear(screen.getByLabelText("Mevcut şifre"));
    await user.type(screen.getByLabelText("Mevcut şifre"), "temp-1");
    await user.click(save);
    expect(await screen.findByText(/Şifre değişti;/)).toBeInTheDocument();
    expect(screen.getByLabelText("Yeni şifre")).toHaveValue("");
    expect(screen.queryByText(/Geçici şifreyle/)).toBeNull();
    expect(calls.filter((x) => x.url === "/auth/password").at(-1)?.body).toEqual({ current: "temp-1", new: "battery-staple-2" });
  });

  it("shows the setup notice and hides the org section while setup is pending", async () => {
    renderPage({ ...ADMIN, role: "operator", mfa_setup_required: true });
    expect(screen.getByRole("status")).toHaveTextContent("zorunlu");
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(calls.some((c) => c.url === "/org")).toBe(false);
  });
});
