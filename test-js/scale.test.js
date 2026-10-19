import { test } from "node:test";
import assert from "node:assert/strict";
import { parseX, niceStep, niceDomain, linearTicks, linear, timeTicks } from "../public/js/chart/scale.js";

test("parseX handles year, month and day strings", () => {
  assert.equal(parseX("2020"), Date.UTC(2020, 0, 1));
  assert.equal(parseX("2020-03"), Date.UTC(2020, 2, 1));
  assert.equal(parseX("2020-03-15"), Date.UTC(2020, 2, 15));
  assert.ok(Number.isNaN(parseX("2020-13")));
  assert.ok(Number.isNaN(parseX("March")));
  assert.ok(Number.isNaN(parseX(null)));
});

test("niceStep rounds up to 1, 2, 5 or 10 times a power of ten", () => {
  assert.equal(niceStep(0.7), 1);
  assert.equal(niceStep(1.3), 2);
  assert.equal(niceStep(3), 5);
  assert.equal(niceStep(7), 10);
  assert.equal(niceStep(130), 200);
  assert.equal(niceStep(0), 1);
});

test("niceDomain widens to tick boundaries and survives a flat range", () => {
  assert.deepEqual(niceDomain([0, 187], 5), [0, 200]);
  assert.deepEqual(niceDomain([3.2, 17.9], 5), [0, 20]);
  assert.deepEqual(niceDomain([12, 38], 5), [10, 40]);
  const [a, b] = niceDomain([5, 5]);
  assert.ok(a < 5 && b > 5);
});

test("linearTicks stays inside the domain with no float noise", () => {
  const { values, step } = linearTicks(0, 1, 5);
  assert.equal(step, 0.2);
  assert.deepEqual(values, [0, 0.2, 0.4, 0.6, 0.8, 1]);
  assert.deepEqual(linearTicks(0, 200, 4).values, [0, 50, 100, 150, 200]);
  assert.deepEqual(linearTicks(-10, 10, 4).values, [-10, -5, 0, 5, 10]);
});

test("linear maps and inverts, including a reversed range", () => {
  const y = linear([0, 100], [300, 0]);
  assert.equal(y(0), 300);
  assert.equal(y(50), 150);
  assert.equal(y.invert(150), 50);
  assert.equal(linear([5, 5], [0, 10])(5), 0);
});

test("timeTicks picks year ticks for long month ranges", () => {
  const t = timeTicks(parseX("2015-01"), parseX("2025-12"), 6, "month");
  assert.ok(t.length >= 3 && t.length <= 7);
  assert.ok(t.every((k) => /^\d{4}$/.test(k.label)));
  assert.ok(t.every((k) => new Date(k.t).getUTCMonth() === 0));
});

test("timeTicks picks month or quarter ticks for short ranges", () => {
  const t = timeTicks(parseX("2024-01"), parseX("2024-12"), 6, "month");
  assert.ok(t.length >= 4);
  assert.equal(t[0].label, "Jan 2024");
  assert.ok(t.slice(1).every((k) => /^[A-Z][a-z]{2}( \d{4})?$/.test(k.label)));
});

test("timeTicks for year data never goes finer than a year", () => {
  const t = timeTicks(parseX("2018"), parseX("2022"), 8, "year");
  assert.deepEqual(
    t.map((k) => k.label),
    ["2018", "2019", "2020", "2021", "2022"],
  );
});

test("timeTicks puts day-data ticks on month starts and handles empty ranges", () => {
  const t = timeTicks(parseX("2024-01-15"), parseX("2025-06-20"), 6, "day");
  assert.ok(t.length >= 2);
  assert.ok(t.every((k) => new Date(k.t).getUTCDate() === 1));
  assert.deepEqual(timeTicks(10, 10), []);
});
