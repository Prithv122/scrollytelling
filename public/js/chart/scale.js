// Scales and ticks. Time values are milliseconds from Date.UTC.
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const fix = (v) => +v.toFixed(10);

/** "YYYY", "YYYY-MM" or "YYYY-MM-DD" -> UTC milliseconds, NaN if invalid. */
export function parseX(s) {
  const m = /^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$/.exec(String(s));
  if (!m) return NaN;
  const mo = m[2] ? +m[2] - 1 : 0;
  const d = m[3] ? +m[3] : 1;
  return mo > 11 || d < 1 || d > 31 ? NaN : Date.UTC(+m[1], mo, d);
}

/** Round up to 1, 2, 5 or 10 times a power of ten. */
export function niceStep(raw) {
  if (!(raw > 0) || !Number.isFinite(raw)) return 1;
  const p = 10 ** Math.floor(Math.log10(raw));
  const f = raw / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}

/** Widen [a, b] to tick boundaries. */
export function niceDomain([a, b], n = 5) {
  if (a === b) {
    const pad = Math.abs(a) * 0.5 || 1;
    a -= pad;
    b += pad;
  }
  const step = niceStep((b - a) / n);
  return [fix(Math.floor(a / step + 1e-9) * step), fix(Math.ceil(b / step - 1e-9) * step)];
}

/** Ticks inside [a, b]: { values, step }. */
export function linearTicks(a, b, n = 5) {
  const step = niceStep((b - a) / n);
  const values = [];
  for (let k = Math.ceil(a / step - 1e-9); k * step <= b + step * 1e-9; k++) values.push(fix(k * step));
  return { values, step };
}

/** f(v) maps domain to range; f.invert maps back. */
export function linear([d0, d1], [r0, r1]) {
  const k = d1 === d0 ? 0 : (r1 - r0) / (d1 - d0);
  const f = (v) => r0 + (v - d0) * k;
  f.invert = (p) => (k === 0 ? d0 : d0 + (p - r0) / k);
  return f;
}

/** Calendar ticks, about n of them: [{ t, label }]. */
export function timeTicks(t0, t1, n = 6, xType = "month") {
  if (!(t1 > t0)) return [];
  const a = new Date(t0);
  const b = new Date(t1);
  const months = (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + b.getUTCMonth() - a.getUTCMonth();
  const out = [];
  let step = [1, 3, 6, 12, 24, 60, 120, 240, 600].find((s) => months / s <= n) || 600;
  if (xType === "year") step = Math.max(step, 12);
  // month index = year * 12 + month, so multiples of `step` land on Jan (12+), quarters, halves
  for (let mi = Math.ceil((a.getUTCFullYear() * 12 + a.getUTCMonth()) / step) * step; ; mi += step) {
    const year = Math.floor(mi / 12);
    const t = Date.UTC(year, mi % 12, 1);
    if (t > t1) break;
    if (t >= t0) out.push({ t, label: step >= 12 ? String(year) : MON[mi % 12] + (mi % 12 === 0 || !out.length ? " " + year : "") });
  }
  return out;
}
