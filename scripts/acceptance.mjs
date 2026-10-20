// Browser acceptance checks for every story page, in headless Chrome:
//   1. keyboard: ArrowDown/PageDown walk focus through every step, and each step becomes the
//      active one and gives the chart a new, non-empty description;
//   2. reduced motion: with prefers-reduced-motion, the chart reaches its final state at once
//      (no tween): the drawing is identical a frame after the step changes and later;
//   3. narrow screens (375 px): no horizontal scroll, and with each step active the chart is
//      on top (not covered) and part of the active card is visible below it;
//   4. no console errors and no failed requests.
import puppeteer from "puppeteer";
import { serve } from "./serve.mjs";

const PAGES = (process.env.PAGES ?? "grid.html,heat.html,air.html").split(",");
const failures = [];
const fail = (page, msg) => failures.push(`${page}: ${msg}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const { base, close } = await serve();
const browser = await puppeteer.launch({ args: ["--no-sandbox"] });

async function open(page, viewport, reduced) {
  const tab = await browser.newPage();
  await tab.setViewport(viewport);
  if (reduced) await tab.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
  tab.on("console", (m) => m.type() === "error" && fail(page, `console error: ${m.text()}`));
  tab.on("pageerror", (e) => fail(page, `page error: ${e.message}`));
  tab.on("requestfailed", (r) => fail(page, `request failed: ${r.url()}`));
  tab.on("response", (r) => r.status() >= 400 && fail(page, `HTTP ${r.status()}: ${r.url()}`));
  await tab.goto(base + page, { waitUntil: "networkidle0" });
  return tab;
}

const snapshot = (tab) =>
  tab.evaluate(() => {
    const svg = document.querySelector("#chart svg");
    return svg ? svg.innerHTML : "";
  });

try {
  for (const page of PAGES) {
    // 1 + 2: keyboard walk with reduced motion, desktop width
    const tab = await open(page, { width: 1350, height: 940 }, true);
    const n = await tab.$$eval(".step", (els) => els.length);
    if (n < 6) fail(page, `only ${n} steps (need at least 6)`);
    await tab.focus(".step");
    const seen = new Set();
    for (let i = 0; i < n; i++) {
      if (i > 0) await tab.keyboard.press(i % 2 ? "ArrowDown" : "PageDown");
      await sleep(120);
      const s = await tab.evaluate(() => {
        const steps = [...document.querySelectorAll(".step")];
        return {
          focused: steps.indexOf(document.activeElement),
          active: steps.findIndex((e) => e.classList.contains("is-active")),
          label: document.querySelector("#chart svg")?.getAttribute("aria-label") ?? "",
        };
      });
      if (s.focused !== i) fail(page, `key press ${i}: focus on step ${s.focused}, expected ${i}`);
      if (s.active !== i) fail(page, `key press ${i}: active step ${s.active}, expected ${i}`);
      if (!s.label.trim()) fail(page, `step ${i}: chart has no aria-label`);
      seen.add(s.label);
      const early = await snapshot(tab);
      await sleep(700);
      if ((await snapshot(tab)) !== early) fail(page, `step ${i}: chart still moving under reduced motion`);
    }
    if (seen.size !== n) fail(page, `${seen.size} distinct chart descriptions for ${n} steps`);
    await tab.keyboard.press("ArrowUp");
    await sleep(120);
    const back = await tab.evaluate(() =>
      [...document.querySelectorAll(".step")].indexOf(document.activeElement),
    );
    if (back !== n - 2) fail(page, `ArrowUp from the last step focused ${back}, expected ${n - 2}`);
    await tab.close();

    // 3: narrow screen
    const m = await open(page, { width: 375, height: 812, isMobile: true, hasTouch: true }, true);
    const overflow = await m.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    if (overflow > 0) fail(page, `375 px: ${overflow} px of horizontal scroll`);
    await m.focus(".step");
    for (let i = 0; i < n; i++) {
      if (i > 0) await m.keyboard.press("ArrowDown");
      await sleep(200);
      const v = await m.evaluate(() => {
        const chart = document.querySelector("#chart").getBoundingClientRect();
        const step = document.querySelector(".step.is-active");
        const card = step?.firstElementChild?.getBoundingClientRect();
        const hit = document.elementFromPoint(chart.left + chart.width / 2, chart.top + chart.height / 2);
        return {
          chartOnTop: !!hit?.closest("#chart"),
          cardVisible: card ? Math.min(card.bottom, innerHeight) - Math.max(card.top, chart.bottom) : -1,
        };
      });
      if (!v.chartOnTop) fail(page, `375 px, step ${i}: chart is covered`);
      if (v.cardVisible < 40) fail(page, `375 px, step ${i}: active card not visible below the chart`);
    }
    await m.close();
    console.log(`${page}: ${n} steps checked`);
  }
} finally {
  await browser.close();
  close();
}

if (failures.length) {
  console.error(failures.join("\n"));
  console.error(`${failures.length} acceptance failure(s)`);
  process.exit(1);
}
console.log("acceptance checks passed");
