import React, { useState, useRef, useEffect } from "react";
import { useLocation, useOutlet } from "react-router-dom";
import { AnimatePresence } from "framer-motion";
import { Sidebar, NAV_ITEMS } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { MobileDrawer } from "@/components/layout/MobileDrawer";
import { BottomTabBar } from "@/components/layout/BottomTabBar";
import { FloatingAssistant } from "@/components/ui/FloatingAssistant";
import { CommandPalette } from "@/components/ui/CommandPalette";
import { AmbientBackground } from "@/components/ui/Ambient";
import { PageTransition } from "@/components/ui/Transitions";
import { CryingBot } from "@/components/visuals/CryingBot";
import { RobotMascot } from "@/components/visuals/RobotMascot";
import { useDatasetStore } from "@/hooks/useDataset";
import { useSettingsStore } from "@/hooks/useSettings";
import type { DatasetCapability } from "@/lib/api";
import { Link } from "react-router-dom";

/** Which dataset capability each analysis page needs. Data, Upload and Settings are never blocked. */
const ROUTE_CAPABILITY: Array<{ prefix: string; capability: DatasetCapability | "usable"; label: string }> = [
  { prefix: "/app/home", capability: "usable", label: "Home" },
  { prefix: "/app/dashboard", capability: "dashboard", label: "Dashboard" },
  { prefix: "/app/insights", capability: "insights", label: "Business Insights" },
  { prefix: "/app/decisions", capability: "insights", label: "Decision Support" },
  { prefix: "/app/what-if", capability: "what_if", label: "What-If Analysis" },
  { prefix: "/app/reports", capability: "reports", label: "Reports" },
  { prefix: "/app/ask", capability: "ask", label: "Ask BizLens" },
];

/** Decides whether the current page can run on the active dataset; returns the gate to show if not. */
function useDatasetGate(pathname: string): React.ReactNode | null {
  const { activeDataset, datasets, isLoading, error, selectDataset } = useDatasetStore();
  const rule = ROUTE_CAPABILITY.find((r) => pathname === r.prefix || pathname.startsWith(`${r.prefix}/`));
  if (!rule) return null;

  if (!activeDataset) {
    if (isLoading) return null;
    if (datasets.length === 0) {
      return (
        <div className="flex flex-col items-center text-center gap-4 py-16 max-w-md mx-auto">
          <RobotMascot size={110} expression="curious" />
          <h2 className="text-2xl font-extrabold text-white">No dataset yet</h2>
          <p className="text-sm text-slate-400">
            {error || `Upload a sales or transactions file and ${rule.label} will be built from it.`}
          </p>
          <Link to="/app/upload" className="rounded-lg bg-orange-500 px-4 py-2 text-xs font-bold text-black hover:bg-orange-400">
            Upload a dataset
          </Link>
        </div>
      );
    }
    return null;
  }

  const suit = activeDataset.suitability;
  if (!suit) return null;
  const ok = rule.capability === "usable" ? suit.usable : suit.usable && suit.capabilities[rule.capability];
  if (ok) return null;

  const reasons = !suit.usable
    ? suit.reasons
    : [`${rule.label} needs ${(suit.missing[rule.capability as DatasetCapability] || ["more columns"]).join(" and ")}, and '${activeDataset.name}' doesn't have one.`];
  const alternatives = datasets
    .filter((d) => d.id !== activeDataset.id && d.suitability?.usable)
    .filter((d) => rule.capability === "usable" || d.suitability?.capabilities?.[rule.capability as DatasetCapability])
    .map((d) => ({ id: d.id, name: d.name }));

  return (
    <CryingBot
      context={`${rule.label} · ${activeDataset.name}`}
      reasons={reasons}
      alternatives={alternatives}
      onSelectAlternative={(id) => void selectDataset(id)}
    />
  );
}

export const AppShell: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const location = useLocation();
  const currentOutlet = useOutlet();
  const datasetGate = useDatasetGate(location.pathname);
  const { fetchDatasets, datasets, activeDataset } = useDatasetStore();
  const fetchSettings = useSettingsStore((s) => s.fetchSettings);

  // Load saved preferences (currency, number format, theme) from the server once per app load
  useEffect(() => {
    void fetchSettings().catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Load the dataset list once for every app page (the gate needs each dataset's suitability)
  useEffect(() => {
    if (datasets.length === 0 && !activeDataset) {
      void fetchDatasets();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const outletsRef = useRef<Record<string, React.ReactNode>>({});

  if (currentOutlet) {
    outletsRef.current[location.pathname] = currentOutlet;
  }

  const getNavIndex = (path: string): number => {
    const idx = NAV_ITEMS.findIndex(
      (item) => path === item.href || path.startsWith(`${item.href}/`)
    );
    return idx !== -1 ? idx : 0;
  };

  const prevPathRef = useRef(location.pathname);
  const prevIndex = getNavIndex(prevPathRef.current);
  const currentIndex = getNavIndex(location.pathname);
  const direction = currentIndex >= prevIndex ? 1 : -1;

  useEffect(() => {
    prevPathRef.current = location.pathname;
  }, [location.pathname]);

  return (
    <div className="min-h-screen flex text-text-main relative">
      <AmbientBackground intensity="subtle" />

      {/* Desktop Sidebar */}
      <div className="hidden lg:block shrink-0 relative z-20">
        <Sidebar
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((c) => !c)}
        />
      </div>

      {/* Mobile Drawer */}
      <MobileDrawer
        isOpen={mobileDrawerOpen}
        onClose={() => setMobileDrawerOpen(false)}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 pb-16 lg:pb-0 relative z-10">
        <TopBar
          onOpenCommandPalette={() => setCommandPaletteOpen(true)}
          onOpenMobileMenu={() => setMobileDrawerOpen(true)}
        />

        <main className="flex-1 px-4 lg:px-6 pt-1.5 lg:pt-2 pb-20 overflow-y-auto flip-card-stage">
          <AnimatePresence mode="wait" initial={false} custom={direction}>
            <PageTransition key={location.pathname} direction={direction}>
              {datasetGate || outletsRef.current[location.pathname] || currentOutlet}
            </PageTransition>
          </AnimatePresence>
        </main>
      </div>

      {/* Mobile Bottom Tab Bar */}
      <BottomTabBar onOpenMore={() => setMobileDrawerOpen(true)} />

      {/* Global Overlays */}
      <FloatingAssistant />
      <CommandPalette
        isOpen={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
      />
    </div>
  );
};
