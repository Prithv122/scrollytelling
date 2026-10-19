import { test } from "node:test";
import assert from "node:assert/strict";
import { formatNum, formatInt, formatPct, tickFormatter, valueFormatter } from "../public/js/chart/format.js";

test("formatNum groups thousands and trims zeros", () => {
  assert.equal(formatNum(1234567), "1,234,567");
  assert.equal(formatNum(3.5), "3.5");
  assert.equal(formatNum(3.14159), "3.14");
  assert.equal(formatNum(1234.56), "1,234.6");
  assert.equal(formatNum(-9876.5, 1), "-9,876.5");
  assert.equal(formatNum(2, 2), "2.00");
});

test("formatters return n/a for missing values", () => {
  assert.equal(formatNum(null), "n/a");
  assert.equal(formatNum(NaN), "n/a");
  assert.equal(formatPct(undefined), "n/a");
  assert.equal(formatInt(null), "n/a");
});

test("formatInt rounds; formatPct treats input as a fraction", () => {
  assert.equal(formatInt(12345.6), "12,346");
  assert.equal(formatPct(0.0912), "9.1%");
  assert.equal(formatPct(0.5), "50%");
  assert.equal(formatPct(0.0912, 0), "9%");
  assert.equal(formatPct(0.0912, 2), "9.12%");
});

test("tickFormatter follows the tick step", () => {
  assert.equal(tickFormatter("num", 0.5)(1.5), "1.5");
  assert.equal(tickFormatter("num", 50)(1500), "1,500");
  assert.equal(tickFormatter("pct", 0.25)(0.75), "75%");
  assert.equal(tickFormatter("pct", 0.005)(0.015), "1.5%");
  assert.equal(tickFormatter("int", 2)(4), "4");
});

test("valueFormatter picks by kind and defaults to num", () => {
  assert.equal(valueFormatter("pct")(0.25), "25%");
  assert.equal(valueFormatter("int")(2.7), "3");
  assert.equal(valueFormatter(undefined)(2.7), "2.7");
});
