// The SVG chart: draws a model, tweens between states, keeps the data table in step.
import { linear, linearTicks, timeTicks, parseX } from "./scale.js";
import { linePath, areaPath } from "./shapes.js";
import { ease, animate } from "./tween.js";
import { buildModel, alignModels, mixModel, settle } from "./model.js";
import { tickFormatter } from "./format.js";
import { nudgeLabels, wrapText, placeAnnotation } from "./layout.js";
import { renderTable } from "./table.js";

const NS = "http://www.w3.org/2000/svg";
let uid = 0;
const num = (v) => typeof v === "number" && Number.isFinite(v);
const noteKey = (a) => `${a.x}|${a.y}|${a.text}`;
const A = (e, attrs) => {
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  return e;
};
const S = (tag, attrs, cls, text) => {
  const e = A(document.createElementNS(NS, tag), attrs);
  if (cls) e.setAttribute("class", cls);
  if (text != null) e.textContent = text;
  return e;
};

/** createChart(container, { xType, height: number | (width) => number }) -> { update(state, { duration }), destroy() } */
export function createChart(container, opts = {}) {
  const xType = opts.xType || "month";
  const clipId = "chart-clip-" + ++uid;
  const root = document.createElement("div");
  root.className = "chart";
  const svg = S("svg", { class: "chart__svg", role: "img", "aria-label": "Chart", focusable: "false" });
  const clipRect = S("rect", {});
  const [gGrid, gRules, gSeries, gNotes] = [0, 0, 0, 0].map(() => S("g", {}));
  svg.append(S("defs", {}), gGrid, gRules, gSeries, gNotes);
  svg.firstChild.append(S("clipPath", { id: clipId }));
  svg.firstChild.firstChild.append(clipRect);
  const details = document.createElement("details");
  details.className = "chart__data";
  details.innerHTML = "<summary>View the data as a table</summary><div class=chart__table></div>";
  const tableBox = details.lastChild;
  // One polite live region for the step text, outside the data table.
  const live = document.createElement("p");
  live.className = "sr-only";
  live.setAttribute("aria-live", "polite");
  root.append(live, svg, details);
  container.append(root);

  const recs = new Map();
  let width = 0;
  let height = 0;
  let model = null;
  let view = { format: "num", rules: [], notes: [], prevNotes: new Set() };
  let anim = null;
  let lastState = null;
  let dirty = false;
  let gone = false;

  const heightFor = (w) =>
    Math.max(200, Math.round(typeof opts.height === "function" ? opts.height(w) : opts.height || 420));
  function measure() {
    width = Math.round(root.clientWidth) || width || 640;
    height = heightFor(width);
    A(svg, { viewBox: `0 0 ${width} ${height}`, width, height });
  }

  function makeRec() {
    const clip = { "clip-path": `url(#${clipId})` };
    const r = {
      g: S("g", { "data-i": recs.size % 8 }),
      body: S("g", {}),
      area: S("path", clip, "series__area"),
      line: S("path", clip, "series__line"),
      lead: S("line", {}, "series__lead"),
      dot: S("circle", { r: 3 }, "series__dot"),
      text: S("text", {}, "series__label"),
      cls: "",
    };
    r.body.append(r.area, r.line, r.lead, r.dot, r.text);
    r.g.append(r.body);
    gSeries.append(r.g);
    return r;
  }

  function draw(m, p) {
    const W = width;
    const H = height;
    const { values: yv, step } = linearTicks(m.yd[0], m.yd[1], Math.max(3, Math.round(H / 70)));
    const yText = yv.map(tickFormatter(view.format, step));
    const widest = Math.max(0, ...m.series.filter((s) => s.hasData).map((s) => (s.label || s.key).length));
    const mL = Math.max(2, ...yText.map((l) => l.length)) * 6.6 + 12;
    const box = { l: mL, t: 26, r: Math.max(mL + 60, W - (Math.max(28, widest ? Math.min(W * 0.34, widest * 6.2 + 16) : 0))), b: H - 28 };
    const xs = linear(m.xd, [box.l, box.r]);
    const ys = linear(m.yd, [box.b, box.t]);
    A(clipRect, { x: box.l, y: box.t - 3, width: box.r - box.l + 4, height: box.b - box.t + 6 });

    const hline = (y, cls) => S("line", { x1: box.l, x2: box.r, y1: y, y2: y }, cls);
    const grid = yv.map((v) => hline(ys(v), v === 0 ? "axis" : "gl"));
    yv.forEach((v, i) => grid.push(S("text", { x: box.l - 6, y: ys(v) + 4, "text-anchor": "end" }, "tick", yText[i])));
    for (const tk of timeTicks(m.xd[0], m.xd[1], Math.max(2, Math.floor((box.r - box.l) / 85)), xType)) {
      const x = xs(tk.t);
      grid.push(S("line", { x1: x, x2: x, y1: box.b, y2: box.b + 4 }, "axis"));
      grid.push(S("text", { x, y: box.b + 17, "text-anchor": "middle" }, "tick", tk.label));
    }
    grid.push(hline(box.b, "axis"));
    if (view.unit) grid.push(S("text", { x: 2, y: 13 }, "unit", view.unit));
    gGrid.replaceChildren(...grid);

    const px = m.t.map(xs);
    const seen = new Set();
    const tags = [];
    for (const s of m.series) {
      seen.add(s.key);
      let r = recs.get(s.key);
      if (!r) {
        recs.set(s.key, (r = makeRec()));
        r.g.setAttribute("class", "series series--" + s.key.replace(/[^\w-]/g, "_"));
      }
      r.g.setAttribute("opacity", s.op);
      const cls = "series__body" + (s.emphasis === "muted" ? " is-muted" : s.emphasis === "focus" ? " is-focus" : "");
      if (r.cls !== cls) r.body.setAttribute("class", (r.cls = cls));
      const top = s.hi.map((v) => (v == null ? null : ys(v)));
      r.line.setAttribute("d", linePath(px, top));
      r.area.setAttribute("d", m.mode === "lines" ? "" : areaPath(px, top, s.lo.map(ys)));
      let last = s.hi.length;
      while (--last >= 0 && !(s.raw[last] != null && m.t[last] <= m.xd[1] + 1 && m.t[last] >= m.xd[0] - 1));
      const show = last >= 0 && s.hasData && s.op > 0.02;
      r.text.setAttribute("display", show ? "" : "none");
      r.lead.setAttribute("display", "none");
      r.dot.setAttribute("display", show && m.mode === "lines" ? "" : "none");
      if (show) {
        const v = m.mode === "lines" ? s.hi[last] : (s.hi[last] + s.lo[last]) / 2;
        tags.push({ r, text: s.label || s.key, x: xs(m.t[last]), y: ys(v) });
      }
    }
    for (const [k, r] of recs) if (!seen.has(k)) (r.g.remove(), recs.delete(k));
    const ny = nudgeLabels(tags.map((t) => t.y), 14, box.t + 6, box.b - 4);
    tags.forEach((t, i) => {
      const x = Math.min(t.x, box.r) + 8;
      A(t.r.dot, { cx: t.x, cy: t.y });
      A(t.r.text, { x, y: ny[i] + 4 });
      if (Math.abs(ny[i] - t.y) > 4) A(t.r.lead, { x1: t.x + 3, y1: t.y, x2: x - 2, y2: ny[i], display: "" });
      if (t.r.text.textContent !== t.text) t.r.text.textContent = t.text;
    });

    // Rule lines sit under the series; their labels go in the top layer with the notes.
    const rules = [];
    const notes = [];
    for (const rule of view.rules) {
      const y = ys(rule.y);
      if (!num(y) || y < box.t - 1 || y > box.b + 1) continue;
      rules.push(hline(y, "rule"));
      notes.push(S("text", { x: box.l + 6, y: y < box.t + 16 ? y + 14 : y - 5 }, "halo", rule.text || ""));
    }
    gRules.replaceChildren(...rules);

    for (const a of view.notes) {
      const x = xs(parseX(a.x));
      const y = ys(a.y);
      if (!num(x) || !num(y) || x < box.l - 1 || x > box.r + 1 || y < box.t - 1 || y > box.b + 1) continue;
      const lines = wrapText(a.text || "", W < 520 ? 20 : 28);
      const pos = placeAnnotation(x, y, lines, box);
      const text = S("text", { x: pos.x, y: pos.y, "text-anchor": pos.anchor }, "halo");
      text.append(...lines.map((l, j) => S("tspan", { x: pos.x, dy: j ? 14 : 0 }, "", l)));
      const g = S("g", { opacity: view.prevNotes.has(noteKey(a)) ? 1 : p }, "note");
      g.append(S("circle", { cx: x, cy: y, r: 4.5 }, "note__dot"), text);
      notes.push(g);
    }
    gNotes.replaceChildren(...notes);
  }

  const stop = () => {
    anim?.cancel();
    anim = null;
  };

  function update(state = {}, { duration = 600 } = {}) {
    if (gone) return;
    const next = buildModel(state);
    view = {
      format: state.y?.format || "num",
      unit: state.y?.label || "",
      rules: Array.isArray(state.rules) ? state.rules : [],
      notes: Array.isArray(state.annotations) ? state.annotations : [],
      prevNotes: new Set(view.notes.map(noteKey)),
    };
    svg.setAttribute("aria-label", state.description || "Chart");
    live.textContent = state.description || "";
    lastState = state;
    dirty = true;
    if (details.open) renderData();
    stop();
    if (!width) measure();
    const { from, to } = alignModels(model, next);
    const still = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    anim = animate(still ? 0 : duration, (t) => {
      if (t >= 1) {
        model = settle(to);
        anim = null;
        draw(model, 1);
      } else {
        draw((model = mixModel(from, to, ease(t))), ease(t));
      }
    });
  }

  function renderData() {
    if (!dirty || !lastState) return;
    tableBox.replaceChildren(renderTable(lastState));
    dirty = false;
  }
  details.addEventListener("toggle", () => details.open && renderData());

  measure();
  const ro =
    typeof ResizeObserver === "function" &&
    new ResizeObserver(() => {
      const w = Math.round(root.clientWidth);
      if (w && (w !== width || Math.abs(heightFor(w) - height) > 1)) {
        measure();
        if (model) draw(model, 1);
      }
    });
  if (ro) ro.observe(container);

  return {
    update,
    destroy() {
      gone = true;
      stop();
      if (ro) ro.disconnect();
      root.remove();
    },
  };
}
