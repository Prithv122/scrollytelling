import { test } from "node:test";
import assert from "node:assert/strict";
import { buildModel, alignModels, mixModel, settle } from "../public/js/chart/model.js";
import { parseX } from "../public/js/chart/scale.js";

const state = (extra = {}) => ({
  series: [
    { key: "a", label: "A", values: [["2020-01", 1], ["2020-02", 2], ["2020-03", 3]] },
    { key: "b", label: "B", values: [["2020-01", 3], ["2020-02", null], ["2020-03", 1]] },
  ],
  ...extra,
});

test("buildModel aligns series on the union x grid, sorted by time", () => {
  const m = buildModel({
    series: [
      { key: "a", values: [["2020-03", 3], ["2020-01", 1]] },
      { key: "b", values: [["2020-02", 9]] },
    ],
  });
  assert.deepEqual(m.xs, ["2020-01", "2020-02", "2020-03"]);
  assert.deepEqual(m.series[0].raw, [1, null, 3]);
  assert.deepEqual(m.series[1].raw, [null, 9, null]);
});

test("lines mode keeps nulls and picks a nice zero-based y domain", () => {
  const m = buildModel(state());
  assert.equal(m.mode, "lines");
  assert.deepEqual(m.series[1].hi, [3, null, 1]);
  assert.equal(m.yd[0], 0);
  assert.ok(m.yd[1] >= 3);
  assert.deepEqual(m.xd, [parseX("2020-01"), parseX("2020-03")]);
});

test("explicit domains are used as given", () => {
  const m = buildModel(state({ y: { domain: [0, 10] }, x: { domain: ["2019-06", "2021-01"] } }));
  assert.deepEqual(m.yd, [0, 10]);
  assert.deepEqual(m.xd, [parseX("2019-06"), parseX("2021-01")]);
});

test("stacked tops equal the column sums; share tops equal 1", () => {
  const stacked = buildModel(state({ mode: "stacked" }));
  assert.deepEqual(stacked.series.at(-1).hi, [4, 2, 4]);
  const share = buildModel(state({ mode: "share" }));
  assert.deepEqual(share.yd, [0, 1]);
  assert.ok(share.series.at(-1).hi.every((v) => Math.abs(v - 1) < 1e-9));
});

test("empty and all-null input do not throw and give a usable model", () => {
  for (const s of [{}, { series: [] }, { series: [{ key: "x", values: [] }] }, { series: [{ key: "x", values: [["2020", null]] }] }]) {
    const m = buildModel(s);
    assert.ok(m.xd[1] > m.xd[0]);
    assert.ok(m.yd[1] > m.yd[0]);
    assert.ok(m.series.every((x) => x.hasData === false));
  }
});

test("a single x value still gives a drawable x domain", () => {
  const m = buildModel({ series: [{ key: "a", values: [["2020-05", 1]] }] });
  assert.ok(m.xd[1] > m.xd[0]);
});

test("alignModels fades new series in and removed series out", () => {
  const prev = buildModel(state());
  const next = buildModel({ series: [prev.series[0], { key: "c", values: [["2020-01", 5]] }].map((s) => ({ key: s.key, values: s.values || [["2020-01", 1], ["2020-02", 2], ["2020-03", 3]] })) });
  const { from, to } = alignModels(prev, next);
  const keys = to.series.map((s) => s.key);
  assert.deepEqual(keys, ["a", "c", "b"]);
  assert.equal(from.series.find((s) => s.key === "c").op, 0);
  assert.equal(to.series.find((s) => s.key === "c").op, 1);
  assert.equal(from.series.find((s) => s.key === "b").op, 1);
  assert.equal(to.series.find((s) => s.key === "b").op, 0);
  assert.deepEqual(settle(to).series.map((s) => s.key), ["a", "c"]);
});

test("alignModels with no previous model fades everything in", () => {
  const next = buildModel(state());
  const { from, to } = alignModels(null, next);
  assert.ok(from.series.every((s) => s.op === 0));
  assert.deepEqual(from.yd, to.yd);
});

test("mixModel returns the endpoints exactly at t = 0 and t = 1", () => {
  const prev = buildModel(state());
  const next = buildModel(state({ mode: "stacked", y: { domain: [0, 20] } }));
  const { from, to } = alignModels(prev, next);
  const m0 = mixModel(from, to, 0);
  const m1 = mixModel(from, to, 1);
  assert.deepEqual(m0.yd, prev.yd);
  assert.deepEqual(m1.yd, [0, 20]);
  assert.deepEqual(m1.series.map((s) => s.hi), to.series.map((s) => s.hi));
  assert.deepEqual(m0.series[0].hi, prev.series[0].hi);
  const mid = mixModel(from, to, 0.5);
  assert.ok(mid.yd[1] > Math.min(prev.yd[1], 20) - 1e-9);
});

test("alignModels maps old values onto a new x grid", () => {
  const prev = buildModel({ series: [{ key: "a", values: [["2020-01", 1], ["2020-02", 2]] }] });
  const next = buildModel({ series: [{ key: "a", values: [["2020-02", 5], ["2020-03", 6]] }] });
  const { from } = alignModels(prev, next);
  assert.deepEqual(from.series[0].hi, [2, 6]); // known x keeps the old value, new x starts at its target
});

test("a new y format or unit snaps the y domain and fades series in instead of tweening", () => {
  const lines = buildModel(state({ y: { format: "num", label: "TWh" } }));
  const share = buildModel(state({ mode: "share", y: { format: "pct", label: "Share" } }));
  const { from, to } = alignModels(lines, share);
  assert.deepEqual(from.yd, share.yd);
  assert.deepEqual(from.series.map((s) => s.op), [0, 0]);
  assert.deepEqual(mixModel(from, to, 0.5).yd, share.yd);
  const same = alignModels(lines, buildModel(state({ y: { label: "TWh" } })));
  assert.deepEqual(same.from.yd, lines.yd); // an omitted format is "num": no snap
  assert.deepEqual(same.from.series.map((s) => s.op), [1, 1]);
});
