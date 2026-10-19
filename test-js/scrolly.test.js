import { test } from "node:test";
import assert from "node:assert/strict";
import { createScrolly } from "../public/js/scrolly.js";

function fakeStep(top, bottom) {
  const handlers = {};
  const classes = new Set();
  const el = {
    tabIndex: -1,
    classes,
    handlers,
    scrolled: 0,
    classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) },
    hasAttribute: () => false,
    getBoundingClientRect: () => ({ top, bottom }),
    addEventListener: (t, f) => (handlers[t] = f),
    removeEventListener: (t) => delete handlers[t],
    focus() {
      handlers.focus?.();
    },
    scrollIntoView() {
      el.scrolled++;
    },
  };
  return el;
}

function setup(offset = 0.5) {
  globalThis.innerHeight = 800;
  const steps = [fakeStep(100, 300), fakeStep(350, 700), fakeStep(700, 1100)];
  const calls = [];
  const s = createScrolly({ steps, onStep: (i) => calls.push(i), offset });
  return { steps, calls, s };
}

test("the step on the trigger line is active on load, exactly once", () => {
  const { steps, calls } = setup();
  assert.deepEqual(calls, [1]);
  assert.ok(steps[1].classes.has("is-active"));
  assert.ok(!steps[0].classes.has("is-active"));
});

test("steps become focusable", () => {
  const { steps } = setup();
  assert.ok(steps.every((s) => s.tabIndex === 0));
});

test("with nothing on the line the last step above it is chosen", () => {
  globalThis.innerHeight = 800;
  const calls = [];
  createScrolly({ steps: [fakeStep(-500, -100), fakeStep(-90, 100), fakeStep(900, 1200)], onStep: (i) => calls.push(i) });
  assert.deepEqual(calls, [1]);
});

test("arrow and page keys move focus and activate the neighbour", () => {
  const { steps, calls } = setup();
  const key = (el, k) => {
    let prevented = false;
    el.handlers.keydown({ key: k, target: el, preventDefault: () => (prevented = true) });
    return prevented;
  };
  assert.equal(key(steps[1], "ArrowDown"), true);
  assert.deepEqual(calls, [1, 2]);
  assert.equal(steps[2].scrolled, 1);
  assert.equal(key(steps[2], "PageDown"), false); // last step: let the page scroll on
  assert.equal(key(steps[2], "PageUp"), true);
  assert.deepEqual(calls, [1, 2, 1]);
  assert.equal(key(steps[0], "ArrowUp"), false);
});

test("destroy clears the active class and listeners", () => {
  const { steps, s } = setup();
  s.destroy();
  assert.ok(!steps[1].classes.has("is-active"));
  assert.equal(steps[1].handlers.keydown, undefined);
});
