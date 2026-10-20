import { test } from "node:test";
import assert from "node:assert/strict";
import { nudgeLabels, wrapText, placeAnnotation } from "../public/js/chart/layout.js";

test("nudgeLabels separates collisions and keeps input order", () => {
  const out = nudgeLabels([100, 101, 102], 14, 0, 300);
  const sorted = [...out].sort((a, b) => a - b);
  for (let i = 1; i < sorted.length; i++) assert.ok(sorted[i] - sorted[i - 1] >= 14 - 1e-9);
  assert.ok(out[0] <= out[1] && out[1] <= out[2]);
});

test("nudgeLabels keeps labels inside the bounds and leaves clear ones alone", () => {
  assert.deepEqual(nudgeLabels([50, 150], 14, 0, 300), [50, 150]);
  const low = nudgeLabels([298, 299, 300], 14, 0, 300);
  assert.ok(Math.max(...low) <= 300);
  assert.ok(Math.min(...low) >= 0);
  assert.deepEqual(nudgeLabels([], 14, 0, 10), []);
});

test("wrapText breaks on words and never loses text", () => {
  const lines = wrapText("Other renewables and bioenergy", 12);
  assert.ok(lines.every((l) => l.length <= 12 || !l.includes(" ")));
  assert.equal(lines.join(" "), "Other renewables and bioenergy");
  assert.deepEqual(wrapText("", 10), []);
  assert.deepEqual(wrapText("Supercalifragilistic", 5), ["Supercalifragilistic"]);
});

test("placeAnnotation flips to stay inside the box", () => {
  const box = { l: 40, t: 20, r: 400, b: 300 };
  const a = placeAnnotation(100, 150, ["Record month"], box);
  assert.equal(a.anchor, "start");
  assert.ok(a.y < 150);
  const b = placeAnnotation(390, 150, ["Record month"], box);
  assert.equal(b.anchor, "end");
  assert.ok(b.x <= box.r);
  const c = placeAnnotation(100, 22, ["Top"], box);
  assert.ok(c.y > 22);
});

test("nudgeLabels never leaves [top, bottom], shrinking the gap when labels cannot all fit", () => {
  const crowded = nudgeLabels([5, 6, 7, 8, 9, 10], 14, 20, 60); // 6 labels, 40 px: gap shrinks to 8
  for (const y of crowded) assert.ok(y >= 20 - 1e-9 && y <= 60 + 1e-9, String(y));
  const sorted = [...crowded].sort((a, b) => a - b);
  for (let i = 1; i < sorted.length; i++) assert.ok(sorted[i] - sorted[i - 1] > 0);
  assert.deepEqual(crowded, [...crowded].sort((a, b) => a - b)); // order preserved
  for (const y of nudgeLabels([-50, 400, 120], 14, 20, 300)) assert.ok(y >= 20 && y <= 300);
});
