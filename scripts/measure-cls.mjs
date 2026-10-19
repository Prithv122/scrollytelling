// Measures cumulative layout shift over a full scroll through every story step.
// Serves public/ itself (no extra dependency), drives headless Chrome with puppeteer, and fails
// if any page at any viewport reaches the registered budget (BUDGETS.md: CLS < 0.02).
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer";

const ROOT = fileURLToPath(new URL("../public/", import.meta.url));
const PAGES = ["index.html", "grid.html", "heat.html", "air.html"];
const VIEWPORTS = [
  { name: "desktop", width: 1350, height: 940 },
  { name: "mobile", width: 375, height: 812, isMobile: true, hasTouch: true },
];
const BUDGET = 0.02;
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
};

const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname)).replace(/^[/\\]+/, "");
  try {
    const body = await readFile(join(ROOT, path || "index.html"));
    res.writeHead(200, { "content-type": TYPES[extname(path)] ?? "application/octet-stream" });
    res.end(body);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}/`;

const browser = await puppeteer.launch({ args: ["--no-sandbox"] });
const results = [];
try {
  for (const vp of VIEWPORTS) {
    for (const page of PAGES) {
      const tab = await browser.newPage();
      await tab.setViewport(vp);
      await tab.evaluateOnNewDocument(() => {
        window.__cls = 0;
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) if (!e.hadRecentInput) window.__cls += e.value;
        }).observe({ type: "layout-shift", buffered: true });
      });
      await tab.goto(base + page, { waitUntil: "networkidle0" });
      const steps = await tab.$$eval(".step", (els) => els.length);
      for (let i = 0; i < steps; i++) {
        await tab.evaluate((n) => document.querySelectorAll(".step")[n].scrollIntoView({ block: "center" }), i);
        await new Promise((r) => setTimeout(r, 800)); // longer than the chart's tween
      }
      const cls = await tab.evaluate(() => window.__cls);
      results.push({ viewport: vp.name, page, steps, cls: Number(cls.toFixed(4)) });
      await tab.close();
    }
  }
} finally {
  await browser.close();
  server.close();
}

console.table(results);
const worst = Math.max(...results.map((r) => r.cls));
console.log(`worst CLS ${worst} (budget < ${BUDGET})`);
process.exit(worst < BUDGET ? 0 : 1);
