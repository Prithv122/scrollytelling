// Data table for the <details> fallback. tableModel is pure; renderTable only builds nodes.
import { buildModel } from "./model.js";
import { valueFormatter, formatPct } from "./format.js";

/** { caption, head, rows }. In share mode cells are each series' share of the column total. */
export function tableModel(state = {}) {
  const m = buildModel(state);
  const share = m.mode === "share";
  const fmt = share ? formatPct : valueFormatter(state.y?.format);
  const unit = state.y?.label;
  return {
    caption: "Chart data" + (share ? ", share of total" : unit ? ", " + unit : ""),
    head: ["Date", ...m.series.map((s) => s.label || s.key)],
    rows: m.xs.map((x, i) => {
      const total = m.series.reduce((sum, s) => sum + (s.raw[i] ?? 0), 0);
      return [x, ...m.series.map((s) => (s.raw[i] === null ? "n/a" : fmt(share ? (total > 0 ? s.raw[i] / total : 0) : s.raw[i])))];
    }),
  };
}

/** Build a <table> (caption, header row, one row per x). `doc` is injectable for tests. */
export function renderTable(state, doc = globalThis.document) {
  const { caption, head, rows } = tableModel(state);
  const el = (tag, text, scope, ...kids) => {
    const e = doc.createElement(tag);
    if (text != null) e.textContent = text;
    if (scope) e.setAttribute("scope", scope);
    e.append(...kids);
    return e;
  };
  return el(
    "table",
    null,
    null,
    el("caption", caption),
    el("thead", null, null, el("tr", null, null, ...head.map((h) => el("th", h, "col")))),
    el("tbody", null, null, ...rows.map((r) => el("tr", null, null, ...r.map((c, i) => (i ? el("td", c) : el("th", c, "row")))))),
  );
}
