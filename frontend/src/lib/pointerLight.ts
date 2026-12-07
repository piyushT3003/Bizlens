/**
 * Pointer light: one listener for the whole app.
 *
 * Every element with the `slab` class gets --lx / --ly (the pointer position in its own
 * coordinates) and --lit (0..1, how close the pointer is). CSS uses these to light the
 * slab's rim and face, so nearby cards catch the light too, not just the hovered one.
 * Cards with `slab-raise` also get a gentle, eased 3D tilt while hovered.
 */

const REACH = 300; // px outside a slab where its rim still catches some light
const MAX_TILT = 3.2; // degrees

type TiltState = { rx: number; ry: number; tx: number; ty: number };

let started = false;

function motionOff(): boolean {
  const attr = document.documentElement.getAttribute("data-motion");
  return attr === "off" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function startPointerLight(): void {
  if (started || typeof window === "undefined") return;
  if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
  started = true;

  let px = -9999;
  let py = -9999;
  let frame = 0;
  const tilts = new WeakMap<HTMLElement, TiltState>();
  const animating = new Set<HTMLElement>();

  const paint = () => {
    frame = 0;
    const slabs = document.querySelectorAll<HTMLElement>(".slab");
    const vh = window.innerHeight;
    const reduced = motionOff();

    slabs.forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.bottom < -REACH || r.top > vh + REACH || r.width === 0) return;
      const dx = Math.max(r.left - px, 0, px - r.right);
      const dy = Math.max(r.top - py, 0, py - r.bottom);
      const dist = Math.hypot(dx, dy);
      const lit = dist >= REACH ? 0 : 1 - dist / REACH;
      el.style.setProperty("--lx", `${(px - r.left).toFixed(0)}px`);
      el.style.setProperty("--ly", `${(py - r.top).toFixed(0)}px`);
      el.style.setProperty("--lit", lit.toFixed(3));

      if (!el.classList.contains("slab-raise")) return;
      const inside = dist === 0 && !reduced;
      const state = tilts.get(el) || { rx: 0, ry: 0, tx: 0, ty: 0 };
      // Large panels tilt less: a full-width table should barely move.
      const scale = Math.min(1, 420 / Math.max(r.width, r.height));
      state.tx = inside ? (0.5 - (py - r.top) / r.height) * 2 * MAX_TILT * scale : 0;
      state.ty = inside ? ((px - r.left) / r.width - 0.5) * 2 * MAX_TILT * scale : 0;
      tilts.set(el, state);
      animating.add(el);
    });

    if (animating.size) tick();
  };

  let tickFrame = 0;
  const tick = () => {
    if (tickFrame) return;
    tickFrame = requestAnimationFrame(() => {
      tickFrame = 0;
      animating.forEach((el) => {
        const s = tilts.get(el);
        if (!s) return animating.delete(el);
        s.rx += (s.tx - s.rx) * 0.14;
        s.ry += (s.ty - s.ry) * 0.14;
        el.style.setProperty("--card-rx", `${s.rx.toFixed(2)}deg`);
        el.style.setProperty("--card-ry", `${s.ry.toFixed(2)}deg`);
        if (Math.abs(s.tx - s.rx) < 0.01 && Math.abs(s.ty - s.ry) < 0.01) animating.delete(el);
      });
      if (animating.size) tick();
    });
  };

  const schedule = () => {
    if (!frame) frame = requestAnimationFrame(paint);
  };

  window.addEventListener(
    "pointermove",
    (e) => {
      px = e.clientX;
      py = e.clientY;
      schedule();
    },
    { passive: true }
  );
  window.addEventListener("scroll", schedule, { passive: true, capture: true });
  document.addEventListener("pointerleave", () => {
    px = -9999;
    py = -9999;
    schedule();
  });
}
