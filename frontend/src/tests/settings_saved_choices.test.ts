import { describe, it, expect, beforeEach, vi } from "vitest";

// The store reads localStorage when the module loads, so each test re-imports it fresh.
describe("Saved preferences are respected on reload", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.resetModules();
  });

  it("keeps a saved USD currency (it used to be forced back to INR)", async () => {
    localStorage.setItem("bizlens_currency", "USD");
    localStorage.setItem("bizlens_number_grouping", "international");
    const { useSettingsStore } = await import("@/hooks/useSettings");
    const prefs = useSettingsStore.getState().preferences;
    expect(prefs.currency).toBe("USD");
    expect(prefs.number_grouping).toBe("international");
  });

  it("keeps reduced motion and compact density", async () => {
    localStorage.setItem("bizlens_motion_level", "reduced");
    localStorage.setItem("bizlens_density", "compact");
    const { useSettingsStore } = await import("@/hooks/useSettings");
    const prefs = useSettingsStore.getState().preferences;
    expect(prefs.motion_level).toBe("reduced");
    expect(prefs.density).toBe("compact");
  });

  it("defaults to INR with lakh/crore grouping when nothing is saved", async () => {
    const { useSettingsStore } = await import("@/hooks/useSettings");
    const prefs = useSettingsStore.getState().preferences;
    expect(prefs.currency).toBe("INR");
    expect(prefs.number_grouping).toBe("lakh_crore");
  });
});
