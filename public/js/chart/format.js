// Number formatters: plain western grouping (1,234), no locale lookups.

/** Up to 2 decimals (1 from 100 up), trailing zeros trimmed; `dec` fixes the decimals. */
export function formatNum(v, dec) {
  if (typeof v !== "number" || !Number.isFinite(v)) return "n/a";
  const [i, f] = (dec == null ? String(+v.toFixed(Math.abs(v) >= 100 ? 1 : 2)) : v.toFixed(dec)).split(".");
  return i.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (f ? "." + f : "");
}

export const formatInt = (v) => formatNum(typeof v === "number" ? Math.round(v) : v, 0);

/** `v` is a fraction: 0.091 -> "9.1%". */
export const formatPct = (v, dec) =>
  typeof v === "number" && Number.isFinite(v) ? formatNum(dec == null ? Math.round(v * 1000) / 10 : v * 100, dec) + "%" : "n/a";

/** Table-cell formatter for "num" | "int" | "pct". */
export const valueFormatter = (kind) => (kind === "pct" ? formatPct : kind === "int" ? formatInt : formatNum);

/** Axis tick formatter; decimals follow the tick step so 0.5 steps read 0.5, 1.0, 1.5. */
export function tickFormatter(kind, step) {
  const dec = (s) => (s > 0 ? Math.max(0, Math.ceil(-Math.log10(s) - 1e-9)) : 0);
  return kind === "pct" ? (v) => formatPct(v, dec(step * 100)) : kind === "int" ? (v) => formatNum(v, 0) : (v) => formatNum(v, dec(step));
}
