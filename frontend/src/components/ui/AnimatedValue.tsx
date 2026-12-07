import React, { useEffect, useRef, useState } from "react";

/**
 * Counts a formatted figure up into place: "₹47.93L", "$7.28M", "1,500", "38.2%".
 *
 * The number inside the string is eased from its previous value to the new one while
 * the prefix, suffix, decimals and grouping stay exactly as the server formatted them,
 * so the final frame is always the real value. Non-numeric text ("--") is shown as is.
 */
const NUMBER_RE = /-?\d[\d,]*(?:\.\d+)?/;

function parse(text: string) {
  const m = text.match(NUMBER_RE);
  if (!m || m.index === undefined) return null;
  const raw = m[0];
  const decimals = raw.includes(".") ? raw.split(".")[1].length : 0;
  const grouping = raw.includes(",") ? (/\d{1,2},\d{2},\d{3}/.test(raw) ? "en-IN" : "en-US") : null;
  return {
    before: text.slice(0, m.index),
    after: text.slice(m.index + raw.length),
    value: Number(raw.replace(/,/g, "")),
    decimals,
    grouping,
  };
}

function motionOff(): boolean {
  if (typeof window === "undefined") return true;
  const attr = document.documentElement.getAttribute("data-motion");
  return attr === "off" || !!window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
}

export const AnimatedValue: React.FC<{ value: string | number; duration?: number; className?: string }> = ({
  value,
  duration = 900,
  className,
}) => {
  const text = String(value);
  const [shown, setShown] = useState(text);
  const lastNumber = useRef<number | null>(null);

  useEffect(() => {
    const target = parse(text);
    if (!target || !Number.isFinite(target.value) || motionOff()) {
      setShown(text);
      if (target) lastNumber.current = target.value;
      return;
    }
    const from = lastNumber.current ?? 0;
    lastNumber.current = target.value;
    if (from === target.value) {
      setShown(text);
      return;
    }
    const fmt = (n: number) =>
      target.grouping
        ? n.toLocaleString(target.grouping, {
            minimumFractionDigits: target.decimals,
            maximumFractionDigits: target.decimals,
          })
        : n.toFixed(target.decimals);

    let raf = 0;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 4);
      if (t >= 1) {
        setShown(text);
        return;
      }
      setShown(target.before + fmt(from + (target.value - from) * eased) + target.after);
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [text, duration]);

  return (
    <span className={className} aria-label={text}>
      <span aria-hidden="true">{shown}</span>
    </span>
  );
};
