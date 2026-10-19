// Path strings and stacking. Pure functions over plain arrays.

const ok = (v) => typeof v === "number" && Number.isFinite(v);
const r = (n) => Math.round(n * 10) / 10;

/** Polyline path over pixel arrays; a null y lifts the pen, so gaps stay gaps. */
export function linePath(px, py) {
  let d = "";
  let run = 0;
  for (let i = 0; i < px.length; i++) {
    if (ok(py[i])) {
      d += (run ? "L" : "M") + r(px[i]) + " " + r(py[i]);
      run++;
    } else {
      if (run === 1) d += "h0"; // lone point: a zero-length stroke shows as a dot with round caps
      run = 0;
    }
  }
  if (run === 1) d += "h0";
  return d;
}

/** Closed band between `hi` and `lo` pixel arrays; breaks wherever either is null. */
export function areaPath(px, hi, lo) {
  let d = "";
  let run = [];
  const flush = () => {
    if (run.length) {
      const up = run.map((i) => r(px[i]) + " " + r(hi[i])).join("L");
      const down = run.reverse().map((i) => r(px[i]) + " " + r(lo[i])).join("L");
      d += "M" + up + "L" + down + "Z";
    }
    run = [];
  };
  for (let i = 0; i < px.length; i++) (ok(hi[i]) && ok(lo[i]) ? run.push(i) : flush());
  flush();
  return d;
}

/**
 * Stack aligned value arrays bottom-up. Null counts as zero, except a column where every series
 * is null, which stays null so the area breaks there.
 * With `normalise`, each column is divided by its total so the stack tops out at 1.
 * Returns [{ lo, hi }] in input order.
 */
export function stackSeries(arrs, normalise = false) {
  const n = Math.max(0, ...arrs.map((a) => a.length));
  const totals = new Array(n).fill(0);
  const seen = new Array(n).fill(false);
  for (const a of arrs) a.forEach((v, i) => ok(v) && ((totals[i] += v), (seen[i] = true)));
  const acc = new Array(n).fill(0);
  return arrs.map((a) => {
    const lo = [];
    const hi = [];
    for (let i = 0; i < n; i++) {
      const k = normalise ? (totals[i] > 0 ? 1 / totals[i] : 0) : 1;
      lo.push(seen[i] ? acc[i] * k : null);
      acc[i] += ok(a[i]) ? a[i] : 0;
      hi.push(seen[i] ? acc[i] * k : null);
    }
    return { lo, hi };
  });
}
