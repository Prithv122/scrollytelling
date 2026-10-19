import { test } from "node:test";
import assert from "node:assert/strict";
import { ease, mixValue, mixArray, animate } from "../public/js/chart/tween.js";

test("ease hits its endpoints and is monotonic", () => {
  assert.equal(ease(0), 0);
  assert.equal(ease(1), 1);
  assert.equal(ease(0.5), 0.5);
  let prev = 0;
  for (let t = 0.05; t <= 1; t += 0.05) {
    assert.ok(ease(t) >= prev);
    prev = ease(t);
  }
});

test("mixValue interpolates and returns exact endpoints", () => {
  assert.equal(mixValue(0, 10, 0), 0);
  assert.equal(mixValue(0, 10, 1), 10);
  assert.equal(mixValue(0, 10, 0.25), 2.5);
});

test("mixValue snaps across a null instead of inventing numbers", () => {
  assert.equal(mixValue(null, 8, 0.3), null);
  assert.equal(mixValue(null, 8, 0.7), 8);
  assert.equal(mixValue(5, null, 0.3), 5);
  assert.equal(mixValue(undefined, 8, 0.1), 8);
});

test("mixArray works over the length of the target", () => {
  assert.deepEqual(mixArray([0, 0], [10, 20], 0.5), [5, 10]);
  assert.deepEqual(mixArray(undefined, [1, 2], 0.5), [1, 2]);
  assert.deepEqual(mixArray([0], [4, 8], 0.5), [2, 8]);
});

test("animate runs frames up to exactly 1 and requests no frame after that", () => {
  let pending = null;
  let requests = 0;
  const env = {
    raf: (f) => ((pending = f), ++requests),
    caf: () => (pending = null),
  };
  const seen = [];
  animate(100, (p) => seen.push(p), env);
  pending(1000);
  pending(1050);
  const before = requests;
  pending(1200);
  assert.deepEqual(seen, [0, 0.5, 1]);
  assert.equal(requests, before);
});

test("animate can be cancelled", () => {
  let pending = null;
  const env = { raf: (f) => ((pending = f), 1), caf: () => (pending = null) };
  const seen = [];
  const a = animate(100, (p) => seen.push(p), env);
  pending(0);
  a.cancel();
  assert.equal(pending, null);
  assert.deepEqual(seen, [0]);
});

test("animate with zero duration finishes synchronously", () => {
  const seen = [];
  animate(0, (p) => seen.push(p));
  assert.deepEqual(seen, [1]);
});
