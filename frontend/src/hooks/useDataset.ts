import { create } from "zustand";
import {
  api,
  DatasetSummary,
  DatasetDetail,
  ColumnMappingItem,
  TransformationHistoryItem,
  TransformationPreviewResponse,
  TransformationApplyResponse,
} from "@/lib/api";

export interface PresetDatasetMetadata {
  id: string;
  name: string;
  description: string;
  source_filename_sanitized: string;
  status: string;
  row_count: number;
  col_count: number;
  quality_score: number;
  created_at: string;
  updated_at: string;
  // Dynamic business metrics
  currency_symbol: string;
  revenue_formatted: string;
  revenue_raw: number;
  gross_profit_formatted: string;
  gross_margin_pct: number;
  total_orders: number;
  // Showcase specific numbers
  exchange_net: string;
  exchange_gross: string;
  exchange_insights: string;
  exchange_features: string;
  exchange_kpis: string;
  exchange_solved: string;
  map_nodes: number;
  map_clusters: number;
  map_flows: number;
  map_throughput: number;
  map_ingestion_stream: string;
  map_active_clusters: number;
  // Category Breakdown
  categories: { name: string; share_pct: number; delta_formatted: string }[];
  // Real period-over-period change of revenue (null when the dataset has no dates)
  revenue_delta_pct?: number | null;
  // Finding & Decision Context
  root_anomaly_title: string;
  root_anomaly_bullets: string[];
  findings: { id: string; title: string; delta: string; risk: string; priority: "high" | "medium" | "low" }[];
}

/**
 * No built-in sample numbers: every dataset shown in BizLens comes from the backend, and the
 * "snapshot" below is filled from the backend's own calculations for the selected dataset.
 */
export const PRESET_DATASETS: PresetDatasetMetadata[] = [];

/** Shown before any dataset is loaded. All numbers are empty, never invented. */
export const EMPTY_SNAPSHOT: PresetDatasetMetadata = {
  id: "",
  name: "No dataset selected",
  description: "",
  source_filename_sanitized: "",
  status: "empty",
  row_count: 0,
  col_count: 0,
  quality_score: 0,
  created_at: "",
  updated_at: "",
  currency_symbol: "₹",
  revenue_formatted: "--",
  revenue_raw: 0,
  gross_profit_formatted: "--",
  gross_margin_pct: 0,
  total_orders: 0,
  exchange_net: "--",
  exchange_gross: "--",
  exchange_insights: "--",
  exchange_features: "--",
  exchange_kpis: "--",
  exchange_solved: "--",
  map_nodes: 0,
  map_clusters: 0,
  map_flows: 0,
  map_throughput: 0,
  map_ingestion_stream: "--",
  map_active_clusters: 0,
  categories: [],
  root_anomaly_title: "",
  root_anomaly_bullets: [],
  findings: [],
};

export const DEFAULT_PRESET: PresetDatasetMetadata = EMPTY_SNAPSHOT;

/**
 * Builds the dataset snapshot (headline numbers, segment shares, top findings) from the backend.
 * Anything the dataset can't provide stays empty ("--" / 0 / []).
 */
async function buildSnapshot(detail: DatasetDetail): Promise<PresetDatasetMetadata> {
  const caps = detail.suitability?.capabilities;
  const base: PresetDatasetMetadata = {
    ...EMPTY_SNAPSHOT,
    id: detail.id,
    name: detail.name,
    description: detail.description || "",
    source_filename_sanitized: detail.source_filename_sanitized,
    status: detail.status,
    row_count: detail.row_count,
    col_count: detail.col_count,
    quality_score: detail.quality_score ?? 0,
    created_at: detail.created_at,
    updated_at: detail.updated_at,
    total_orders: detail.row_count,
    map_nodes: detail.row_count,
    exchange_features: `${detail.col_count} Columns`,
    exchange_gross: `${detail.row_count.toLocaleString()} Rows`,
  };
  if (caps && !caps.dashboard) return base;

  const [metricsRes, catRes, regionRes, findingsRes] = await Promise.allSettled([
    api.queryAnalytics({
      dataset_id: detail.id,
      metric_ids: ["total_revenue", "total_orders", "gross_profit", "gross_margin_pct"],
      compare_to_previous: true,
    }),
    api.getBreakdown({ dataset_id: detail.id, dimension_role: "category", metric_ids: ["total_revenue"] }),
    api.getBreakdown({ dataset_id: detail.id, dimension_role: "region", metric_ids: ["total_revenue"] }),
    caps && !caps.insights ? Promise.reject(new Error("insights unavailable")) : api.getFindings(detail.id),
  ]);

  if (metricsRes.status === "fulfilled") {
    const m = metricsRes.value.metrics || {};
    const rev = m.total_revenue;
    if (rev?.is_available !== false && typeof rev?.value === "number") {
      base.revenue_raw = rev.value;
      base.revenue_formatted = rev.formatted_value || "--";
      base.exchange_net = `${rev.formatted_value} Revenue`;
      base.map_ingestion_stream = rev.formatted_value || "--";
      base.revenue_delta_pct = typeof rev.delta_pct === "number" ? rev.delta_pct : null;
    }
    const gp = m.gross_profit;
    if (gp?.is_available !== false && typeof gp?.value === "number") {
      base.gross_profit_formatted = gp.formatted_value || "--";
    }
    const gm = m.gross_margin_pct;
    if (gm?.is_available !== false && typeof gm?.value === "number") {
      base.gross_margin_pct = gm.value;
    }
    const orders = m.total_orders;
    if (orders?.is_available !== false && typeof orders?.value === "number") {
      base.total_orders = orders.value;
    }
  }

  const segments =
    catRes.status === "fulfilled" && catRes.value.length > 0
      ? catRes.value
      : regionRes.status === "fulfilled"
      ? regionRes.value
      : [];
  base.categories = segments.map((b) => ({
    name: String(b.dimension_value),
    share_pct: b.share_pct,
    delta_formatted:
      typeof b.metrics?.total_revenue === "number" && base.revenue_raw
        ? `${b.share_pct.toFixed(1)}% of revenue`
        : "--",
  }));
  const regionCount = regionRes.status === "fulfilled" ? regionRes.value.length : 0;
  base.map_clusters = regionCount;
  base.map_active_clusters = regionCount;
  base.map_flows = segments.length;
  base.exchange_kpis = `${base.categories.length} Segments`;

  if (findingsRes.status === "fulfilled") {
    const fs = findingsRes.value.findings || [];
    base.findings = fs.map((f) => ({
      id: f.id,
      title: f.title,
      delta: f.evidence?.impact_formatted || "--",
      risk: f.kind === "risk" ? "High" : f.kind === "anomaly" ? "Medium" : "Low",
      priority: f.priority,
    }));
    base.exchange_insights = `${fs.length} Insights`;
    base.exchange_solved = `${findingsRes.value.high_priority_count ?? 0} High Priority`;
    const top = fs.slice(0, 3);
    if (top.length > 0) {
      base.root_anomaly_title = top[0].title;
      base.root_anomaly_bullets = top.map((f) => `${f.title}${f.evidence?.impact_formatted ? ` (${f.evidence.impact_formatted})` : ""}`);
    }
  }
  return base;
}

interface DatasetState {
  datasets: DatasetSummary[];
  activeDataset: DatasetDetail | null;
  activePreset: PresetDatasetMetadata;
  transformations: TransformationHistoryItem[];
  isLoading: boolean;
  error: string | null;

  fetchDatasets: () => Promise<void>;
  selectDataset: (id: string) => Promise<void>;
  setActivePreset: (preset: PresetDatasetMetadata) => void;
  uploadDataset: (file: File, name?: string) => Promise<DatasetDetail>;
  loadDemoDataset: () => Promise<DatasetDetail>;
  deleteDataset: (id: string) => Promise<void>;
  confirmMapping: (id: string, mapping: Record<string, ColumnMappingItem>) => Promise<void>;
  fetchTransformations: (datasetId: string) => Promise<void>;
  previewTransformation: (
    versionId: string,
    type: string,
    parameters?: Record<string, any>
  ) => Promise<TransformationPreviewResponse>;
  applyTransformation: (
    versionId: string,
    type: string,
    parameters?: Record<string, any>,
    label?: string,
    lockVersion?: number
  ) => Promise<TransformationApplyResponse>;
  activateVersion: (datasetId: string, versionId: string) => Promise<void>;
}

export const useDatasetStore = create<DatasetState>((set, get) => {
  return {
    datasets: [],
    activeDataset: null,
    activePreset: EMPTY_SNAPSHOT,
    transformations: [],
    isLoading: false,
    error: null,

    fetchDatasets: async () => {
      set({ isLoading: true, error: null });
      try {
        const serverList = await api.getDatasets();
        set({ datasets: serverList, isLoading: false });

        if (serverList.length === 0) {
          set({ activeDataset: null, activePreset: EMPTY_SNAPSHOT });
          return;
        }
        // Keep the current dataset if it still exists; otherwise pick the first usable one
        const currentActiveId = get().activeDataset?.id;
        const targetId =
          currentActiveId && serverList.some((d) => d.id === currentActiveId)
            ? currentActiveId
            : (serverList.find((d) => d.suitability?.usable !== false) || serverList[0]).id;
        if (targetId !== currentActiveId || !get().activePreset.id) {
          await get().selectDataset(targetId);
        }
      } catch (err: any) {
        set({ isLoading: false, error: err?.message || "Could not load datasets from the BizLens server." });
      }
    },

    selectDataset: async (id: string) => {
      set({ isLoading: true, error: null });
      try {
        const detail = await api.getDataset(id);
        // Show the dataset immediately, then fill the snapshot from backend calculations
        set({
          activeDataset: detail,
          activePreset: { ...EMPTY_SNAPSHOT, id: detail.id, name: detail.name, row_count: detail.row_count, col_count: detail.col_count },
        });
        const snapshot = await buildSnapshot(detail);
        if (get().activeDataset?.id === detail.id) {
          set({ activePreset: snapshot, isLoading: false });
        }
      } catch (err: any) {
        set({ error: err?.message || "Could not load dataset.", isLoading: false });
      }
    },

    setActivePreset: (preset: PresetDatasetMetadata) => {
      // Selecting a snapshot always reloads the real dataset from the server
      if (preset?.id) {
        void get().selectDataset(preset.id);
      }
    },

    uploadDataset: async (file: File, name?: string) => {
      set({ isLoading: true, error: null });
      try {
        const detail = await api.uploadDataset(file, name);
        set((state) => ({
          activeDataset: detail,
          datasets: [detail, ...state.datasets.filter((d) => d.id !== detail.id)],
          isLoading: false,
        }));
        await get().selectDataset(detail.id);
        return detail;
      } catch (err: any) {
        set({ error: err.message, isLoading: false });
        throw err;
      }
    },

    loadDemoDataset: async () => {
      set({ isLoading: true, error: null });
      try {
        const detail = await api.loadDemoDataset();
        set((state) => ({
          activeDataset: detail,
          datasets: [detail, ...state.datasets.filter((d) => d.id !== detail.id)],
          isLoading: false,
        }));
        await get().selectDataset(detail.id);
        return detail;
      } catch (err: any) {
        set({ error: err?.message || "Could not load the demo dataset.", isLoading: false });
        throw err;
      }
    },

    deleteDataset: async (id: string) => {
      set({ isLoading: true, error: null });
      try {
        try {
          await api.deleteDataset(id);
        } catch (e) {
          console.warn("Server delete dataset response:", e);
        }

        const remaining = get().datasets.filter((d) => d.id !== id);
        set({ datasets: remaining, isLoading: false });

        if (get().activeDataset?.id === id) {
          if (remaining.length > 0) {
            await get().selectDataset(remaining[0].id);
          } else {
            set({ activePreset: EMPTY_SNAPSHOT, activeDataset: null });
          }
        }
      } catch (err: any) {
        set({ error: err.message, isLoading: false });
        throw err;
      }
    },

    confirmMapping: async (id: string, mapping: Record<string, ColumnMappingItem>) => {
      set({ isLoading: true, error: null });
      try {
        await api.updateColumnMapping(id, mapping);
        const list = await api.getDatasets();
        set({ datasets: list });
        await get().selectDataset(id);
      } catch (err: any) {
        set({ error: err.message, isLoading: false });
        throw err;
      }
    },

    fetchTransformations: async (datasetId: string) => {
      try {
        const history = await api.getTransformationHistory(datasetId);
        set({ transformations: history });
      } catch (err: any) {
        set({ error: err.message });
      }
    },

    previewTransformation: async (
      versionId: string,
      type: string,
      parameters?: Record<string, any>
    ) => {
      return api.previewTransformation(versionId, type, parameters);
    },

    applyTransformation: async (
      versionId: string,
      type: string,
      parameters?: Record<string, any>,
      label?: string,
      lockVersion?: number
    ) => {
      set({ isLoading: true, error: null });
      try {
        const res = await api.applyTransformation(
          versionId,
          type,
          parameters,
          label,
          lockVersion
        );
        const detail = await api.getDataset(res.dataset_id);
        const list = await api.getDatasets();
        const history = await api.getTransformationHistory(res.dataset_id);
        const currentPreset = get().activePreset;
        const updatedPreset = currentPreset
          ? { ...currentPreset, quality_score: res.new_quality_score ?? currentPreset.quality_score ?? 100 }
          : undefined;
        set({
          activeDataset: detail,
          activePreset: updatedPreset || currentPreset,
          datasets: list,
          transformations: history,
          isLoading: false,
        });
        return res;
      } catch (err: any) {
        set({ error: err.message, isLoading: false });
        throw err;
      }
    },

    activateVersion: async (datasetId: string, versionId: string) => {
      set({ isLoading: true, error: null });
      try {
        await api.activateDatasetVersion(datasetId, versionId);
        const list = await api.getDatasets();
        set({ datasets: list });
        await get().selectDataset(datasetId);
      } catch (err: any) {
        set({ error: err.message, isLoading: false });
        throw err;
      }
    },
  };
});
