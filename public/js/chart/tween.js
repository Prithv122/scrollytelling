// Numeric interpolation and a small rAF driver. Only numbers are tweened, never path strings.

export const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

/** Interpolate; across a null end the value snaps to the side that exists once past halfway. */
export function mixValue(a, b, t) {
  if (a === undefined || t >= 1) return b;
  if (t <= 0) return a;
  return a == null || b == null ? (t < 0.5 ? a : b) : a + (b - a) * t;
}

export const mixArray = (a, b, t) => b.map((v, i) => mixValue(a && a[i], v, t));

/** Call onFrame(0..1) per animation frame, last call exactly 1; duration <= 0 means once, now. `env` injects raf/caf. */
export function animate(duration, onFrame, env = {}) {
  if (!(duration > 0)) {
    onFrame(1);
    return { cancel() {} };
  }
  const raf = env.raf || ((f) => globalThis.requestAnimationFrame(f));
  const caf = env.caf || ((id) => globalThis.cancelAnimationFrame(id));
  let id;
  let start;
  let live = true;
  const tick = (ts) => {
    if (!live) return;
    start ??= ts;
    const p = Math.min(1, (ts - start) / duration);
    if (p < 1) id = raf(tick);
    else live = false;
    onFrame(p);
  };
  id = raf(tick);
  return {
    cancel() {
      live = false;
      caf(id);
    },
  };
}
