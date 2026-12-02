import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import i18n from "../i18n";
import { type Column, DataTable } from "./DataTable";
import { formatSi, formatTime } from "./format";
import { KpiCard } from "./KpiCard";
import { StatusBadge } from "./StatusBadge";

describe("format", () => {
  it("scales SI units", () => {
    expect(formatSi(1234567, "W", "tr")).toBe("1,23 MW");
    expect(formatSi(950, "W", "en")).toBe("950 W");
    expect(formatSi(27_600, "Wh", "en", 1)).toBe("27.6 kWh");
    expect(formatSi(null, "W", "tr")).toBe("—");
  });
  it("shows Istanbul time", () => {
    expect(formatTime("2026-06-21T07:00:00Z", "en")).toContain("10:00:00");
  });
});

describe("StatusBadge", () => {
  it("pairs a glyph with a text label and falls back to unknown", async () => {
    await i18n.changeLanguage("tr");
    const { rerender } = render(<StatusBadge status="fault" />);
    expect(screen.getByText("Arıza")).toHaveAttribute("data-status", "fault");
    expect(screen.getByText("■")).toHaveAttribute("aria-hidden", "true");
    rerender(<StatusBadge status="weird" />);
    expect(screen.getByText("Bilinmiyor")).toHaveAttribute("data-status", "unknown");
  });
});

describe("KpiCard", () => {
  it("renders label, value and hint", () => {
    render(<KpiCard label="Anlık güç" value="1,2 MW" hint="350 inverter" tone="ok" />);
    const card = screen.getByRole("region", { name: "Anlık güç" });
    expect(within(card).getByText("1,2 MW")).toHaveClass("text-ok");
    expect(within(card).getByText("350 inverter")).toBeInTheDocument();
  });
});

describe("DataTable", () => {
  type Row = { id: number; name: string; p: number | null };
  const rows: Row[] = [
    { id: 1, name: "INV10", p: 5 },
    { id: 2, name: "INV2", p: null },
    { id: 3, name: "INV1", p: 9 },
  ];
  const cols: Column<Row>[] = [
    { key: "name", header: "Ad", cell: (r) => r.name, sortValue: (r) => r.name },
    { key: "p", header: "Güç", cell: (r) => r.p ?? "—", sortValue: (r) => r.p, align: "right" },
  ];
  const names = () => screen.getAllByRole("row").slice(1).map((r) => r.firstChild?.textContent);

  it("sorts asc, desc, then restores order; empty values last", async () => {
    render(<DataTable rows={rows} columns={cols} rowKey={(r) => r.id} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /Ad/ }));
    expect(names()).toEqual(["INV1", "INV2", "INV10"]); // numeric-aware
    await user.click(screen.getByRole("button", { name: /Güç/ }));
    expect(names()).toEqual(["INV10", "INV1", "INV2"]);
    await user.click(screen.getByRole("button", { name: /Güç/ }));
    expect(screen.getByRole("columnheader", { name: /Güç/ })).toHaveAttribute("aria-sort", "descending");
    await user.click(screen.getByRole("button", { name: /Güç/ }));
    expect(names()).toEqual(["INV10", "INV2", "INV1"]);
  });

  it("shows an empty state", () => {
    render(<DataTable rows={[]} columns={cols} rowKey={(r) => r.id} />);
    expect(screen.getByText(i18n.t("common.empty"))).toBeInTheDocument();
  });
});
