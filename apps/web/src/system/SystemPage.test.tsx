import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { type SystemHealth, SystemPage } from "./SystemPage";

const NOW = "2026-12-02T12:00:00Z";
const HEALTH: SystemHealth = {
  now: NOW,
  version: "0.0.1",
  db_bytes: 52_000_000,
  services: [
    { service: "api", instance: "h:1", version: "0.0.1", started_at: NOW, last_seen: NOW, up: true, info: {} },
    { service: "collector", instance: "h:2", version: "0.0.1", started_at: NOW, last_seen: NOW, up: true, info: {} },
    { service: "schedule", instance: "h:3", version: "0.0.1", started_at: NOW, last_seen: "2026-12-02T11:00:00Z", up: false, info: {} },
  ],
  gateways: [
    { site: "GES01", gateway: "GES01-GW1", connected: true, p95_ms: 42, error_rate: 0.012, last_ok_at: NOW, online: 35, offline: 0 },
    { site: "GES02", gateway: "GES02-GW1", connected: false, p95_ms: null, error_rate: 1, last_ok_at: null, online: 0, offline: 35 },
  ],
  backup: { last_at: "2026-12-01T23:30:00Z", file: "sunowl-20261201-233000.dump", bytes: 1e7, verify_ok: false, problems: ["measurements: 9 satır, beklenen 10"], count: 3 },
  devices: { online: 35, offline: 35 },
};
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });

describe("system health page", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("tr");
    vi.stubGlobal("fetch", vi.fn(async () => json(200, HEALTH)));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows services, gateways and a failed restore check", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <SystemPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Sistem sağlığı" })).toBeInTheDocument();
    expect(screen.getByText("2 / 3")).toBeInTheDocument();
    expect(screen.getByText("1 servis yanıt vermiyor")).toBeInTheDocument();
    expect(screen.getByText("1 / 2")).toBeInTheDocument();
    expect(screen.getByText("35 / 70")).toBeInTheDocument();
    expect(screen.getByText("12,5 sa önce")).toBeInTheDocument();
    expect(screen.getByText("Geri yükleme denetimi başarısız")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("measurements");
    const gw = screen.getByRole("table", { name: "Gateway'ler" });
    expect(within(gw).getByText("GES02-GW1")).toBeInTheDocument();
    expect(within(gw).getByText("1,2 %")).toBeInTheDocument();
  });
});
