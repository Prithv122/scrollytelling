// State -> drawable model (aligned arrays, domains), and mixing of two models. No DOM.
import { parseX, niceDomain } from "./scale.js";
import { stackSeries } from "./shapes.js";
import { mixArray, mixValue } from "./tween.js";

const num = (v) => typeof v === "number" && Number.isFinite(v);
const DAY = 864e5;
const pair = (d) => Array.isArray(d) && d.length === 2 && d.every(num) && d[1] > d[0];

/**
 * hi/lo are the drawn band edges in data units (lines: hi = values, lo = 0);
 * raw keeps the original values (null = missing) for the data table.
 */
export function buildModel(state = {}) {
  const mode = state.mode === "stacked" || state.mode === "share" ? state.mode : "lines";
  const src = Array.isArray(state.series) ? state.series : [];
  const times = new Map();
  for (const s of src) {
    for (const p of s?.values || []) {
      const t = parseX(p?.[0]);
      if (num(t)) times.set(String(p[0]), t);
    }
  }
  const xs = [...times.keys()].sort((a, b) => times.get(a) - times.get(b));
  const t = xs.map((k) => times.get(k));
  const at = new Map(xs.map((k, i) => [k, i]));
  const raws = src.map((s) => {
    const a = new Array(xs.length).fill(null);
    for (const p of s?.values || []) {
      const i = at.get(String(p?.[0]));
      if (i !== undefined && num(p[1])) a[i] = p[1];
    }
    return a;
  });
  const bands = mode === "lines" ? raws.map((a) => ({ hi: a, lo: a.map(() => 0) })) : stackSeries(raws, mode === "share");
  const series = src.map((s, i) => ({
    key: String(s?.key ?? i),
    label: String(s?.label ?? s?.key ?? ""),
    emphasis: s?.emphasis === "focus" || s?.emphasis === "muted" ? s.emphasis : "normal",
    raw: raws[i],
    ...bands[i],
    op: 1,
    hasData: raws[i].some((v) => v !== null),
  }));

  let xd = Array.isArray(state.x?.domain) ? state.x.domain.map(parseX) : [];
  if (!pair(xd)) {
    xd = !t.length
      ? [Date.UTC(2000, 0, 1), Date.UTC(2001, 0, 1)]
      : t[0] === t[t.length - 1]
        ? [t[0] - 30 * DAY, t[0] + 30 * DAY]
        : [t[0], t[t.length - 1]];
  }
  let yd = state.y?.domain;
  if (pair(yd)) yd = yd.slice();
  else if (mode === "share") yd = [0, 1];
  else {
    const all = series.flatMap((s) => s.hi.filter(num));
    yd = all.length ? niceDomain([Math.min(0, ...all), Math.max(...all)], 5) : [0, 1];
  }
  return { mode, xs, t, series, xd, yd, axis: `${state.y?.format || "num"}|${state.y?.label || ""}` };
}

const onGrid = (arr, fromXs, toXs, fallback) => {
  const idx = new Map(fromXs.map((k, i) => [k, i]));
  return toXs.map((k, i) => (idx.has(k) ? arr[idx.get(k)] : fallback ? fallback[i] : null));
};

/**
 * Pair the model on screen (`prev`, may be null) with the next one so every series has a
 * start and an end: new series fade in, removed ones fade out. Returns { from, to }.
 */
export function alignModels(prev, next) {
  // A new y format or unit is a new axis: snap it and fade the series in, so ticks never mix scales.
  if (prev && prev.axis !== next.axis) prev = { ...prev, series: [], yd: next.yd };
  const old = new Map((prev?.series || []).map((s) => [s.key, s]));
  const keep = new Set(next.series.map((s) => s.key));
  const from = next.series.map((s) => {
    const p = old.get(s.key);
    if (!p) return { ...s, op: 0 };
    return { ...s, op: p.op, hi: onGrid(p.hi, prev.xs, next.xs, s.hi), lo: onGrid(p.lo, prev.xs, next.xs, s.lo) };
  });
  const leavers = (prev?.series || [])
    .filter((p) => !keep.has(p.key) && p.op > 0)
    .map((p) => ({ ...p, raw: onGrid(p.raw, prev.xs, next.xs), hi: onGrid(p.hi, prev.xs, next.xs), lo: onGrid(p.lo, prev.xs, next.xs) }));
  return {
    from: { ...next, xd: prev ? prev.xd : next.xd, yd: prev ? prev.yd : next.yd, series: [...from, ...leavers] },
    to: { ...next, series: [...next.series, ...leavers.map((s) => ({ ...s, op: 0 }))] },
  };
}

/** The in-between model at eased progress t. */
export function mixModel(from, to, t) {
  return {
    ...to,
    xd: mixArray(from.xd, to.xd, t),
    yd: mixArray(from.yd, to.yd, t),
    series: to.series.map((s, i) => ({
      ...s,
      hi: mixArray(from.series[i].hi, s.hi, t),
      lo: mixArray(from.series[i].lo, s.lo, t),
      op: mixValue(from.series[i].op, s.op, t),
    })),
  };
}

/** Drop series that have faded out completely. */
export const settle = (m) => ({ ...m, series: m.series.filter((s) => s.op > 0) });
