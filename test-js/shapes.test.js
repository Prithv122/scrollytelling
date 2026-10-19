import { test } from "node:test";
import assert from "node:assert/strict";
import { linePath, areaPath, stackSeries } from "../public/js/chart/shapes.js";

test("linePath breaks on null", () => {
  const d = linePath([0, 10, 20, 30, 40], [5, 6, null, 8, 9]);
  assert.equal(d, "M0 5L10 6M30 8L40 9");
});

test("linePath marks a lone point and tolerates empty and all-null input", () => {
  assert.equal(linePath([0, 10, 20], [null, 4, null]), "M10 4h0");
  assert.equal(linePath([], []), "");
  assert.equal(linePath([0, 1], [null, null]), "");
});

test("areaPath closes each run and splits on a gap", () => {
  const two = areaPath([0, 10, 20, 30, 40], [1, 2, null, 4, 5], [5, 6, 7, 8, 9]);
  assert.equal(two.match(/M/g).length, 2);
  assert.equal(two.match(/Z/g).length, 2);
  assert.equal(areaPath([0], [null], [null]), "");
});

test("stackSeries accumulates bottom-up and treats null as zero", () => {
  const [a, b] = stackSeries([
    [1, 2, null],
    [3, null, 4],
  ]);
  assert.deepEqual(a.lo, [0, 0, 0]);
  assert.deepEqual(a.hi, [1, 2, 0]);
  assert.deepEqual(b.lo, [1, 2, 0]);
  assert.deepEqual(b.hi, [4, 2, 4]);
});

test("stackSeries sums to the column total, and to 1 when normalised", () => {
  const data = [
    [2, 0, 5],
    [6, 0, 5],
    [2, 0, 0],
  ];
  assert.deepEqual(stackSeries(data).at(-1).hi, [10, 0, 10]);
  const share = stackSeries(data, true);
  assert.deepEqual(
    share.at(-1).hi.map((v) => +v.toFixed(9)),
    [1, 0, 1],
  ); // an empty column stays 0 instead of dividing by zero
  assert.equal(share[0].hi[0], 0.2);
});

test("stackSeries breaks on a column where every series is null", () => {
  const [a, b] = stackSeries([[1, null], [2, null]]);
  assert.deepEqual(a.hi, [1, null]);
  assert.deepEqual(b.lo, [1, null]);
});

test("stackSeries is safe with no series or all-null series", () => {
  assert.deepEqual(stackSeries([]), []);
  const [s] = stackSeries([[null, null]], true);
  assert.deepEqual(s.hi, [null, null]);
});
