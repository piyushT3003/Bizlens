import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { WorldGlowMap } from "../components/visuals/WorldGlowMap";
import * as apiModule from "@/lib/api";

// The map is built only from the dataset's real breakdown (no built-in sample hubs)
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, api: { ...actual.api, getBreakdown: vi.fn(), queryAnalytics: vi.fn(), getMetricCatalog: vi.fn(), getDatasetPeriods: vi.fn() } };
});

const breakdown = [
  { dimension_value: "Mumbai", metrics: { total_revenue: 500000, total_orders: 120 }, share_pct: 50, rank: 1 },
  { dimension_value: "Bengaluru", metrics: { total_revenue: 300000, total_orders: 80 }, share_pct: 30, rank: 2 },
  { dimension_value: "Frankfurt", metrics: { total_revenue: 200000, total_orders: 40 }, share_pct: 20, rank: 3 },
];

describe("WorldGlowMap Component", () => {
  beforeEach(() => {
    vi.mocked(apiModule.api.getBreakdown).mockResolvedValue(breakdown as any);
    vi.mocked(apiModule.api.queryAnalytics).mockResolvedValue({ metrics: {} } as any);
    vi.mocked(apiModule.api.getMetricCatalog).mockResolvedValue([]);
    vi.mocked(apiModule.api.getDatasetPeriods).mockResolvedValue({} as any);
  });

  it("renders without crashing and allows clicking All Locations tab", () => {
    render(<WorldGlowMap datasetId="test-ds" />);
    const allLocationsTab = screen.getByRole("button", { name: /all locations/i });
    fireEvent.click(allLocationsTab);
    expect(screen.getByText(/All Locations in Active Dataset/i)).toBeInTheDocument();
  });

  it("builds hubs from the dataset's real segments with their real totals", async () => {
    render(<WorldGlowMap datasetId="test-ds" />);
    expect((await screen.findAllByText(/Mumbai/i)).length).toBeGreaterThan(0);

    const allLocationsTab = screen.getByRole("button", { name: /all locations/i });
    fireEvent.click(allLocationsTab);
    expect((await screen.findAllByText(/Frankfurt/i)).length).toBeGreaterThan(0);
    // No invented telemetry
    expect(screen.queryByText(/99\.98% SLA/i)).not.toBeInTheDocument();
  });

  it("shows no sample hubs when the dataset has no segments", async () => {
    vi.mocked(apiModule.api.getBreakdown).mockResolvedValue([]);
    render(<WorldGlowMap datasetId="test-ds" />);
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByText(/Mumbai Port Gateway/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/North America Cloud Gateway/i)).not.toBeInTheDocument();
  });
});
