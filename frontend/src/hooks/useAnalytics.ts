import { useState, useEffect, useCallback } from "react";
import {
  api,
  MetricResult,
  BreakdownItem,
  LineageRecord,
  MetricCatalogItem,
} from "@/lib/api";
import { useDatasetStore } from "@/hooks/useDataset";
import { useSettingsStore, formatCurrencyAmount } from "@/hooks/useSettings";

export interface PeriodOptionItem {
  key: string;
  label: string;
  start?: string;
  end?: string;
}

export function useAnalytics() {
  const { activeDataset, activePreset } = useDatasetStore();
  const { settings, preferences } = useSettingsStore();
  const prefCurrency = preferences?.currency || settings?.preferences?.currency || "INR";
  const prefGrouping = preferences?.number_grouping || settings?.preferences?.number_grouping || (prefCurrency === "INR" ? "lakh_crore" : "international");

  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [selectedPeriod, setSelectedPeriod] = useState<string>("all");
  const [periodOptions, setPeriodOptions] = useState<PeriodOptionItem[]>([
    { key: "all", label: "All Time" },
  ]);

  const [metrics, setMetrics] = useState<Record<string, MetricResult> | null>(null);
  const [breakdown, setBreakdown] = useState<BreakdownItem[] | null>(null);
  const [lineage, setLineage] = useState<LineageRecord | null>(null);
  const [catalog, setCatalog] = useState<MetricCatalogItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const dsId = activeDataset?.id || activePreset?.id || "";

  // 1. Fetch authentic dataset periods (quarters/months) whenever dataset changes
  useEffect(() => {
    let isCancelled = false;
    setSelectedCategory(null);
    setSelectedPeriod("all");
    if (!dsId) {
      setPeriodOptions([{ key: "all", label: "All Time" }]);
      return;
    }

    api.getDatasetPeriods(dsId)
      .then((info) => {
        if (isCancelled) return;
        const opts: PeriodOptionItem[] = [{ key: "all", label: "All Time" }];
        if (info && info.available_quarters && info.available_quarters.length > 0) {
          for (const q of info.available_quarters) {
            opts.push({ key: q.key, label: q.label, start: q.start, end: q.end });
          }
        } else if (info && info.available_months && info.available_months.length > 0) {
          for (const m of info.available_months.slice(-6)) {
            opts.push({ key: m.key, label: m.label, start: m.start, end: m.end });
          }
        }
        setPeriodOptions(opts);
      })
      .catch(() => {
        if (!isCancelled) {
          setPeriodOptions([{ key: "all", label: "All Time" }]);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [dsId]);

  // 2. Fetch authentic metrics & category breakdown directly from DuckDB
  const loadData = useCallback(async () => {
    if (!dsId) {
      setMetrics(null);
      setBreakdown([]);
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    setError(null);

    try {
      // Metric catalog availability
      const cat = await api.getMetricCatalog(dsId).catch(() => []);
      setCatalog(cat);

      const filters: Record<string, any> = {};
      if (selectedCategory && selectedCategory !== "All Categories") {
        filters.categories = [selectedCategory];
      }

      if (selectedPeriod && selectedPeriod !== "all" && selectedPeriod !== "All Time") {
        const opt = periodOptions.find((p) => p.key === selectedPeriod);
        if (opt?.start && opt?.end) {
          filters.date_range = { start: opt.start, end: opt.end };
        }
      }

      const queryRes = await api.queryAnalytics({
        dataset_id: dsId,
        metric_ids: [
          "total_revenue",
          "total_orders",
          "gross_profit",
          "gross_margin_pct",
          "total_units",
          "avg_order_value",
        ],
        filters: Object.keys(filters).length > 0 ? filters : undefined,
        compare_to_previous: true,
      });

      // Dynamically format currency metrics with user preferences
      const processedMetrics: Record<string, MetricResult> = {};
      for (const [key, item] of Object.entries(queryRes.metrics)) {
        if (item.unit === "currency" && typeof item.value === "number") {
          processedMetrics[key] = {
            ...item,
            formatted_value: formatCurrencyAmount(item.value, prefCurrency, prefGrouping),
          };
        } else {
          processedMetrics[key] = item;
        }
      }

      setMetrics(processedMetrics);
      setLineage(queryRes.lineage || null);

      // Authentic category breakdown (does not self-filter by category so all categories remain visible)
      try {
        const breakdownFilters: Record<string, any> = {};
        if (filters.date_range) {
          breakdownFilters.date_range = filters.date_range;
        }
        if (filters.regions) {
          breakdownFilters.regions = filters.regions;
        }
        const brkRes = await api.getBreakdown({
          dataset_id: dsId,
          dimension_role: "category",
          metric_ids: ["total_revenue", "total_orders"],
          filters: Object.keys(breakdownFilters).length > 0 ? breakdownFilters : undefined,
        });
        setBreakdown(brkRes && brkRes.length > 0 ? brkRes : []);
      } catch {
        setBreakdown([]);
      }
    } catch (err: any) {
      console.error("DuckDB analytics query failed:", err);
      setError(err?.message || "Failed to query analytics engine");
      setMetrics(null);
      setBreakdown([]);
    } finally {
      setIsLoading(false);
    }
  }, [dsId, selectedCategory, selectedPeriod, periodOptions, prefCurrency, prefGrouping]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return {
    metrics,
    breakdown,
    lineage,
    catalog,
    selectedCategory,
    setSelectedCategory,
    selectedPeriod,
    setSelectedPeriod,
    periodOptions,
    isLoading,
    error,
    refresh: loadData,
  };
}
