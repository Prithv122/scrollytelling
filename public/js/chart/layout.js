// Label collision, text wrapping and annotation placement.

/** Spread y positions at least `gap` apart inside [top, bottom] (the gap shrinks if they cannot fit); input order is kept. */
export function nudgeLabels(ys, gap, top, bottom) {
  const order = ys.map((y, i) => i).sort((a, b) => ys[a] - ys[b]);
  const g = Math.max(0, Math.min(gap, (bottom - top) / Math.max(1, ys.length - 1)));
  const out = ys.slice();
  order.forEach((i, k) => (out[i] = Math.max(out[i], k ? out[order[k - 1]] + g : top)));
  for (let k = order.length - 1; k >= 0; k--) {
    out[order[k]] = Math.min(out[order[k]], k < order.length - 1 ? out[order[k + 1]] - g : bottom);
  }
  return out;
}

/** Greedy word wrap; a single word longer than maxChars keeps its own line. */
export function wrapText(text, maxChars) {
  const lines = [];
  let cur = "";
  for (const w of String(text).split(/\s+/).filter(Boolean)) {
    if (cur && (cur + " " + w).length > maxChars) (lines.push(cur), (cur = w));
    else cur = cur ? cur + " " + w : w;
  }
  return cur ? [...lines, cur] : lines;
}

/** Text spot for a dot at (px, py), flipped left or below to stay inside box { l, t, r, b }. */
export function placeAnnotation(px, py, lines, box, charW = 6.3, lineH = 14) {
  const w = Math.max(0, ...lines.map((l) => l.length)) * charW;
  const flip = px + 7 + w > box.r;
  let y = py - 9 - (lines.length - 1) * lineH;
  if (y - lineH < box.t) y = py + 17;
  return {
    x: flip ? Math.max(px - 7, Math.min(box.r, box.l + w)) : px + 7,
    y: Math.min(y, box.b - (lines.length - 1) * lineH - 2),
    anchor: flip ? "end" : "start",
  };
}
