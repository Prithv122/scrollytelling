import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import story from "../public/js/stories/grid.js";
import { buildModel } from "../public/js/chart/model.js";

const data = JSON.parse(readFileSync(new URL("../public/data/grid.json", import.meta.url), "utf8"));

test("every grid chart state has a y domain that fits its data with headroom", () => {
  for (const [i, s] of story(data).entries()) {
    if (s.mode !== "lines") continue;
    const m = buildModel(s);
    const max = Math.max(...m.series.flatMap((x) => x.hi.filter((v) => v != null)));
    assert.ok(m.yd[0] <= 0 && m.yd[1] > max, `state ${i}: domain ${m.yd} vs max ${max}`);
  }
});
