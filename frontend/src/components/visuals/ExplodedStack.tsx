import React, { useEffect, useRef } from "react";
import { motion, useMotionValue, useReducedMotion, useSpring, useTransform } from "framer-motion";
import { ShieldCheck, Sparkles, FileSpreadsheet, Database } from "lucide-react";

/**
 * The BizLens pipeline as an exploded 3D stack of glass planes:
 *   bottom — the file as uploaded (messy amounts and dates)
 *   middle — the figures DuckDB computed from it
 *   top    — the explanation Gemini wrote, checked by the guardrail
 * The planes rise apart on load and the whole stack turns gently toward the pointer.
 */

const W = 420;
const H = 240;
const GAP = 175;

const rows = [
  ["31/01/2024", "Pune", "₹1,23,456"],
  ["01-02-2024", "Mumbai", "Rs. 4,500"],
  ["Feb 3, 2024", "Delhi", "(1,200)"],
  ["45325", "Chennai", "₹ 88,190"],
  ["05/02/2024", "Bengaluru", "₹2,04,000"],
];

const bars = [38, 52, 44, 61, 58, 72, 66, 80, 74, 88, 83, 96];

const Plane: React.FC<{
  level: number;
  delay: number;
  reduced: boolean;
  tone?: "base" | "mid" | "top";
  children: React.ReactNode;
}> = ({ level, delay, reduced, tone = "base", children }) => (
  <motion.div
    className={`stack-plane stack-plane-${tone}`}
    style={{ width: W, height: H, transformStyle: "preserve-3d" }}
    initial={reduced ? { z: level * GAP, opacity: 1 } : { z: 0, opacity: 0 }}
    animate={{ z: level * GAP, opacity: 1 }}
    transition={{ duration: 1.1, delay, ease: [0.16, 1, 0.3, 1] }}
  >
    {children}
  </motion.div>
);

/** A glowing pillar from a plane's corner up to the plane above it */
const Pillar: React.FC<{ x: number; y: number; level: number; delay: number; reduced: boolean }> = ({
  x,
  y,
  level,
  delay,
  reduced,
}) => (
  <motion.div
    aria-hidden="true"
    className="stack-pillar"
    style={{ left: x, top: y, height: GAP, transformOrigin: "50% 0%", rotateX: 90 }}
    initial={reduced ? { z: level * GAP, scaleY: 1 } : { z: 0, scaleY: 0 }}
    animate={{ z: level * GAP, scaleY: 1 }}
    transition={{ duration: 1.1, delay, ease: [0.16, 1, 0.3, 1] }}
  />
);

export const ExplodedStack: React.FC<{ className?: string }> = ({ className }) => {
  const reduced = !!useReducedMotion();
  const ref = useRef<HTMLDivElement | null>(null);
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const sx = useSpring(mx, { stiffness: 60, damping: 18 });
  const sy = useSpring(my, { stiffness: 60, damping: 18 });
  const rotX = useTransform(sy, (v) => 58 - v * 5);
  const rotZ = useTransform(sx, (v) => -30 + v * 7);

  useEffect(() => {
    if (reduced) return;
    const onMove = (e: PointerEvent) => {
      mx.set(e.clientX / window.innerWidth - 0.5);
      my.set(e.clientY / window.innerHeight - 0.5);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, [mx, my, reduced]);

  const corners = [
    [0, 0],
    [W, 0],
    [0, H],
    [W, H],
  ];

  return (
    <div
      ref={ref}
      className={`relative flex items-center justify-center ${className || ""}`}
      style={{ perspective: 2000, height: 640 }}
      role="img"
      aria-label="BizLens turns a messy sales file into computed figures, then into an AI explanation that is checked number by number."
    >
      {/* Floor glow under the stack */}
      <div className="absolute left-1/2 top-[62%] -translate-x-1/2 w-[520px] h-[200px] rounded-[50%] bg-brand-orange/25 blur-[70px]" />

      <motion.div
        className="relative"
        style={{
          width: W,
          height: H,
          transformStyle: "preserve-3d",
          rotateX: rotX,
          rotateZ: rotZ,
          y: 150,
        }}
      >
        {/* Level 0: the file as uploaded */}
        <Plane level={0} delay={0.1} reduced={reduced}>
          <div className="stack-tag">
            <FileSpreadsheet className="w-3.5 h-3.5" /> Your file, as uploaded
          </div>
          <div className="px-5 pt-11 space-y-1.5 font-mono text-[13.5px]">
            {rows.map((r, i) => (
              <div key={i} className="grid grid-cols-[1.1fr_1fr_1fr] gap-3 text-text-muted/90 border-b border-white/5 pb-1.5">
                <span>{r[0]}</span>
                <span>{r[1]}</span>
                <span className="text-brand-amber/90 text-right">{r[2]}</span>
              </div>
            ))}
          </div>
        </Plane>

        {/* Level 1: computed figures */}
        <Plane level={1} delay={0.35} reduced={reduced} tone="mid">
          <div className="stack-tag">
            <Database className="w-3.5 h-3.5" /> Computed in DuckDB
          </div>
          <div className="px-5 pt-12 flex items-end justify-between gap-6">
            <div>
              <div className="text-[13px] text-text-muted">Revenue, last 12 months</div>
              <div className="font-display text-[40px] leading-none font-semibold text-text-main mt-1.5 tabular-nums">
                ₹47.93 L
              </div>
              <div className="text-[13px] text-status-positive mt-1.5 font-semibold">+5.9% vs last month</div>
            </div>
            <div className="flex items-end gap-[5px] h-[110px]">
              {bars.map((b, i) => (
                <motion.span
                  key={i}
                  className="w-[9px] rounded-t-[3px] bg-gradient-to-t from-brand-deepOrange via-brand-orange to-brand-amber shadow-[0_0_10px_rgba(255,122,26,0.5)]"
                  initial={reduced ? { height: `${b}%` } : { height: 0 }}
                  animate={{ height: `${b}%` }}
                  transition={{ duration: 0.9, delay: 0.9 + i * 0.05, ease: [0.16, 1, 0.3, 1] }}
                />
              ))}
            </div>
          </div>
        </Plane>

        {/* Level 2: the explanation */}
        <Plane level={2} delay={0.6} reduced={reduced} tone="top">
          <div className="stack-tag">
            <Sparkles className="w-3.5 h-3.5" /> Explained by AI
          </div>
          <div className="px-5 pt-12 space-y-4">
            <p className="text-[18px] leading-snug text-text-main font-medium">
              Revenue rose <span className="stack-fact">5.9%</span> last month to{" "}
              <span className="stack-fact">₹47.93 L</span>. Electronics in Pune drove most of the growth.
            </p>
            <div className="inline-flex items-center gap-1.5 rounded-full border border-status-positive/40 bg-status-positive/10 px-2.5 py-1 text-[12.5px] font-semibold text-status-positive">
              <ShieldCheck className="w-3.5 h-3.5" /> Both numbers match the computed figures
            </div>
          </div>
        </Plane>

        {corners.map(([x, y], i) => (
          <React.Fragment key={i}>
            <Pillar x={x} y={y} level={0} delay={0.3} reduced={reduced} />
            <Pillar x={x} y={y} level={1} delay={0.55} reduced={reduced} />
          </React.Fragment>
        ))}
      </motion.div>
    </div>
  );
};
