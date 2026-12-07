import { useState, useEffect } from "react";
import { useDatasetStore } from "@/hooks/useDataset";
import { api } from "@/lib/api";

/** Number of open + applied findings for the active dataset (empty when unknown). */
export function useDecisionBadge(): number | string {
  const { activeDataset } = useDatasetStore();
  const [badgeCount, setBadgeCount] = useState<number | string>("");

  useEffect(() => {
    let active = true;
    const dsId = activeDataset?.id;
    setBadgeCount("");
    if (!dsId || activeDataset?.suitability?.capabilities?.insights === false) return;

    api
      .getFindings(dsId)
      .then((res) => {
        if (!active) return;
        if (res && typeof res.total_findings === "number") {
          const actionable = (res.open_count || 0) + (res.applied_count || 0);
          setBadgeCount(actionable > 0 ? actionable : res.total_findings);
        }
      })
      .catch(() => {
        if (active) setBadgeCount("");
      });

    return () => {
      active = false;
    };
  }, [activeDataset?.id, activeDataset?.suitability?.capabilities?.insights]);

  return badgeCount;
}
