import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { type ChartsSearch, ChartsPage, parseSearch } from "./ChartsPage";

const chart = vi.fn();
vi.mock("../charts/EChart", () => ({
  EChart: ({ option, label }: { option: { series: { name: string }[] }; label: string }) => {
    chart(option);
    return <div role="img" aria-label={label} data-series={option.series.map((s) => s.name).join("|")} />;
  },
  token: (_: string, f: string) => f,
}));

const devices = [11, 12, 13].map((id) => ({
  id, site_id: 1, gateway: "GW", name: `INV${id}`, slave_id: id, profile: "p", tags: [], nominal_kw: 27.6,
  enabled: true, status: "online", last_seen: null,
}));
const calls: string[] = [];
let last: ChartsSearch = {};

function Harness({ initial }: { initial: ChartsSearch }) {
  const [s, setS] = useState(initial);
  last = s;
  return <ChartsPage search={s} onChange={(n) => setS(n)} />;
}

describe("ChartsPage", () => {
  beforeEach(async () => {
    calls.length = 0;
    await i18n.changeLanguage("tr");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        calls.push(url);
        if (url === "/api/sites") return new Response(JSON.stringify([{ id: 1, code: "GES01", name: "", tz: "", installed_kw: 1, curtail_mode: "" }]));
        if (url === "/api/sites/1/devices") return new Response(JSON.stringify(devices));
        const m = /^\/api\/devices\/(\d+)\/series\?/.exec(url);
        if (m) {
          return new Response(JSON.stringify({
            device_id: Number(m[1]), point: "ac_power_w", unit: "W", bucket: "5m",
            points: [["2026-06-21T07:00:00Z", 1000 * Number(m[1])]],
          }));
        }
        return new Response("{}", { status: 404 });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("parses search params defensively", () => {
    expect(parseSearch({ site: "3", devices: "1,2", point: "ac_power_w", range: "week", date: "2026-06-21" })).toEqual({
      site: 3, devices: "1,2", point: "ac_power_w", range: "week", date: "2026-06-21",
    });
    expect(parseSearch({ site: "x", devices: "1;drop", point: "A B", range: "decade", date: "21.06.2026" })).toEqual({});
  });

  it("compares inverters, changes range and downloads CSV", async () => {
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <Harness initial={{ date: "2026-06-21" }} />
      </QueryClientProvider>,
    );
    const img = await screen.findByRole("img", { name: "Zaman serisi grafiği" });
    await waitFor(() => expect(img).toHaveAttribute("data-series", "INV11"));
    const first = calls.find((c) => c.startsWith("/api/devices/11/series"))!;
    const q = new URL(first, "http://x").searchParams;
    expect(q.get("point")).toBe("ac_power_w");
    expect(q.get("from")).toBe("2026-06-20T21:00:00.000Z");
    expect(q.get("to")).toBe("2026-06-21T21:00:00.000Z");
    expect(screen.getByText("Çözünürlük: 5 dk")).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: "INV13" }));
    await waitFor(() => expect(img).toHaveAttribute("data-series", "INV11|INV13"));
    expect(last.devices).toBe("11,13");

    await user.click(screen.getByRole("radio", { name: "Ay" }));
    expect(last.range).toBe("month");
    await waitFor(() => expect(calls.some((c) => c.includes("from=2026-05-31T21%3A00%3A00.000Z"))).toBe(true));
    await user.click(screen.getByRole("button", { name: "Önceki" }));
    expect(last.date).toBe("2026-05-21");
    await user.selectOptions(screen.getByRole("combobox", { name: "Değer" }), "temp_inverter_c");
    expect(last.point).toBe("temp_inverter_c");

    const created: Blob[] = [];
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: (b: Blob) => (created.push(b), "blob:x"), revokeObjectURL: () => {} }));
    await waitFor(() => expect(screen.getByRole("button", { name: "CSV indir" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "CSV indir" }));
    expect(created).toHaveLength(1);
    const text = await created[0]!.text();
    expect(text).toContain("ts_utc,ts_local,INV11");
    expect(text).toContain("INV13");
  });
});
