import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { RouterProvider, createMemoryRouter } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { useDatasetStore, EMPTY_SNAPSHOT } from "@/hooks/useDataset";
import type { DatasetDetail, DatasetSuitability } from "@/lib/api";

vi.mock("@/components/visuals/AICore", () => ({ AICore: () => <div /> }));

const page = (label: string) => <div>{label} page content</div>;

function renderAt(path: string) {
  const router = createMemoryRouter(
    [
      {
        path: "/app",
        element: <AppShell />,
        children: [
          { path: "dashboard", element: page("Dashboard") },
          { path: "what-if", element: page("WhatIf") },
          { path: "data", element: page("Data") },
        ],
      },
    ],
    { initialEntries: [path] }
  );
  return render(<RouterProvider router={router} />);
}

function setDataset(suitability: DatasetSuitability) {
  const ds = {
    id: "ds-1",
    name: "students.csv",
    source_filename_sanitized: "students.csv",
    status: "ready",
    row_count: 50,
    col_count: 4,
    created_at: "",
    updated_at: "",
    versions: [],
    suitability,
  } as DatasetDetail;
  useDatasetStore.setState({
    datasets: [ds],
    activeDataset: ds,
    activePreset: { ...EMPTY_SNAPSHOT, id: ds.id, name: ds.name },
    isLoading: false,
    fetchDatasets: vi.fn(async () => {}),
  });
}

const allCaps = { dashboard: true, insights: true, forecast: true, what_if: true, reports: true, ask: true };

describe("Crying bot for datasets that can't be analysed", () => {
  beforeEach(() => {
    useDatasetStore.setState({ datasets: [], activeDataset: null, activePreset: EMPTY_SNAPSHOT });
  });

  it("blocks analysis pages for an unusable dataset with 'Snap! Try another'", () => {
    setDataset({
      level: "unusable",
      usable: false,
      reasons: ["No sales or revenue column was found."],
      capabilities: { dashboard: false, insights: false, forecast: false, what_if: false, reports: false, ask: false },
      missing: {},
    });
    renderAt("/app/dashboard");
    expect(screen.getByTestId("crying-bot")).toBeInTheDocument();
    expect(screen.getByText(/Snap! Try another/i)).toBeInTheDocument();
    expect(screen.getByText(/No sales or revenue column/i)).toBeInTheDocument();
    expect(screen.queryByText(/Dashboard page content/i)).not.toBeInTheDocument();
  });

  it("only blocks the page whose columns are missing", () => {
    setDataset({
      level: "limited",
      usable: true,
      reasons: [],
      capabilities: { ...allCaps, what_if: false },
      missing: { what_if: ["a cost or profit column"] },
    });
    renderAt("/app/what-if");
    expect(screen.getByText(/What-If Analysis needs a cost or profit column/i)).toBeInTheDocument();
  });

  it("lets a usable dataset through", () => {
    setDataset({ level: "ready", usable: true, reasons: [], capabilities: allCaps, missing: {} });
    renderAt("/app/dashboard");
    expect(screen.getByText(/Dashboard page content/i)).toBeInTheDocument();
    expect(screen.queryByTestId("crying-bot")).not.toBeInTheDocument();
  });

  it("never blocks the Data page, so the dataset can be fixed", () => {
    setDataset({
      level: "unusable",
      usable: false,
      reasons: ["No sales or revenue column was found."],
      capabilities: { dashboard: false, insights: false, forecast: false, what_if: false, reports: false, ask: false },
      missing: {},
    });
    renderAt("/app/data");
    expect(screen.getByText(/Data page content/i)).toBeInTheDocument();
  });
});
