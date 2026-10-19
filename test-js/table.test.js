import { test } from "node:test";
import assert from "node:assert/strict";
import { tableModel, renderTable } from "../public/js/chart/table.js";

// Minimal stand-in for the DOM: elements that record tag, text, attributes and children.
const fakeDoc = {
  createElement(tag) {
    return {
      tag,
      text: "",
      attrs: {},
      children: [],
      set textContent(v) {
        this.text = String(v);
      },
      setAttribute(k, v) {
        this.attrs[k] = v;
      },
      append(...kids) {
        this.children.push(...kids);
      },
    };
  },
};

const state = {
  y: { label: "TWh", format: "num" },
  series: [
    { key: "solar", label: "Solar", values: [["2024-01", 1.234], ["2024-02", null]] },
    { key: "coal", label: "Coal", values: [["2024-01", 1200], ["2024-02", 1300.5]] },
  ],
};

test("tableModel has a caption, a header and one row per x", () => {
  const t = tableModel(state);
  assert.equal(t.caption, "Chart data, TWh");
  assert.deepEqual(t.head, ["Date", "Solar", "Coal"]);
  assert.deepEqual(t.rows, [
    ["2024-01", "1.23", "1,200"],
    ["2024-02", "n/a", "1,300.5"],
  ]);
});

test("share mode shows each series as a percentage of the column", () => {
  const t = tableModel({ ...state, mode: "share" });
  assert.equal(t.caption, "Chart data, share of total");
  assert.deepEqual(t.rows[1], ["2024-02", "n/a", "100%"]);
});

test("tableModel copes with an empty state", () => {
  const t = tableModel({});
  assert.deepEqual(t.head, ["Date"]);
  assert.deepEqual(t.rows, []);
});

test("renderTable builds table > caption, thead, tbody with scoped headers", () => {
  const table = renderTable(state, fakeDoc);
  assert.equal(table.tag, "table");
  const [caption, thead, tbody] = table.children;
  assert.equal(caption.tag, "caption");
  assert.equal(thead.children[0].children.length, 3);
  assert.ok(thead.children[0].children.every((th) => th.tag === "th" && th.attrs.scope === "col"));
  assert.equal(tbody.children.length, 2);
  const row = tbody.children[0].children;
  assert.equal(row[0].tag, "th");
  assert.equal(row[0].attrs.scope, "row");
  assert.equal(row[1].tag, "td");
  assert.equal(row[2].text, "1,200");
});
