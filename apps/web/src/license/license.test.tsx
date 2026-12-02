import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { LicenseBanner, LicenseSection, type LicenseStatus } from "./license";

const BASE: LicenseStatus = {
  state: "valid",
  writes_allowed: true,
  problems: [],
  warnings: [],
  grace_until: null,
  days_left: 300,
  usage_mwp: 9.66,
  license: { id: "L-1", licensee: "Demo Enerji", max_mwp: 12, issued_at: "2026-12-01", expires_at: "2027-12-31" },
  error: null,
};
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });

function show(status: LicenseStatus, ui = <LicenseBanner />) {
  vi.stubGlobal("fetch", vi.fn(async () => json(200, status)));
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("licence banner", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
  });
  afterEach(() => vi.unstubAllGlobals());

  it("is silent for a valid or unenforced licence", async () => {
    const { container } = show(BASE);
    await new Promise((r) => setTimeout(r, 20));
    expect(container).toBeEmptyDOMElement();
  });

  it("warns during the grace period and names the problem", async () => {
    show({ ...BASE, state: "grace", problems: ["expired"], grace_until: "2026-12-10T00:00:00Z" });
    expect(await screen.findByRole("status")).toHaveTextContent(/lisans süresi doldu.*kapanacak/);
  });

  it("shows read-only mode as an alert", async () => {
    show({ ...BASE, state: "readonly", writes_allowed: false, problems: ["over_capacity"] });
    expect(await screen.findByRole("alert")).toHaveTextContent(/salt okuma.*kurulu güç lisansı aşıyor/);
  });

  it("warns before expiry", async () => {
    show({ ...BASE, warnings: ["expiring"], days_left: 12 });
    expect(await screen.findByRole("status")).toHaveTextContent("12 gün içinde");
  });

  it("settings panel shows licensee, expiry and capacity", async () => {
    show(BASE, <LicenseSection />);
    expect(await screen.findByText("Demo Enerji")).toBeInTheDocument();
    expect(screen.getByText("2027-12-31")).toBeInTheDocument();
    expect(screen.getByText(/9,66 \/ 12,00 MWp/)).toBeInTheDocument();
  });
});
