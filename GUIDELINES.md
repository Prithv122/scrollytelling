# scrollytelling — B3

**Tier:** 3 · **Category:** B — Web dev HTML/CSS · **Wave:** 4

The project's own engineering guide. Root rules in `../GUIDELINES.md` apply.

## What this is

> **Scope decision, 2026-10-20 (owner).** This three-chapter design (grid, air, heat) explicitly
> supersedes and replaces the single climate-story brief approved on
> 2026-09-30 (one weather story from #22's marts, "the hottest city changes with the season").
> The owner chose three India stories instead. A UPI-vs-cash story was dropped the same day: no
> openly licensed, keyless source exists (NPCI is behind a bot wall, RBI is "All Rights Reserved",
> data.gov.in holds annual figures only); `heat` replaced it. Kept from that brief: no chart library, no build
> step, prose numbers generated from data and tested, Lighthouse >= 95 x4, JS <= 20 kB gzip,
> CLS < 0.02, and a caveat step where the data can't support a claim. Changed: data is reduced by a
> Python pipeline to JSON (sources are tens of MB) instead of CSV parsed in the browser.

Three scroll-driven data stories about India, drawn by one hand-built SVG chart engine in vanilla
JavaScript (no chart library, no framework, no build step):

| Id | Story | Data |
|---|---|---|
| `grid` | India's power grid: how fast solar grew, and whether coal actually fell | Ember monthly electricity data (CC BY 4.0) |
| `heat` | India's heat: are the metros getting more very hot days? | Open-Meteo historical weather API, ERA5-Land reanalysis 1980–2025 (CC BY 4.0) |
| `air` | India's air: the seasonal PM2.5 cycle, Delhi against other metros | US State Department AirNow monitors, hourly PM2.5 2016–2026 (US federal work, public domain) |

## Stack

- **Front end:** HTML5, CSS3, vanilla ES modules in `public/`. Deployed as-is to GitHub Pages.
- **Data pipeline:** Python 3.13 + `uv`, package `storydata` in `src/`. It downloads the raw
  sources, reduces them to small JSON files in `public/data/`, and checks the stories' numbers.
- **Checks:** `pytest` + `ruff` (pipeline and fact check), `node --test` (chart engine, no
  dependencies), `html-validate`, Lighthouse CI (≥ 95 on all four categories).

## Non-negotiables

1. **No number in the text is typed by hand.** Every number a reader sees in a page's body (header,
   steps, `<noscript>`, footer) sits in an element with `data-fact="<story>.<key>"`, and its text
   must equal `facts.<key>.display` in that story's JSON. Years the data decides are facts too, and
   so are method constants that live in code (thresholds, block sizes, resample counts). The only
   unbound numbers allowed are citations and identifiers inside `data-ref` or `<code>` (a licence
   name, a statute, a DOI, a URL, a query parameter) and the fixed terms PM2.5 and µg/m³. Number
   words ("five", "twice") count as numbers. `aria-label`, `title` and `alt` follow the same rule;
   `<title>` and the meta description may hold years only. `uv run storydata check` (also a
   pytest) enforces all of it. Direction words ("rose", "fell", "highest") are guarded by claims
   tests per story that read the committed JSON.
2. **No chart library.** Scales, ticks, paths, stacking, transitions and the data table are ours.
3. **Accessible without the visuals.** Each chart has an `aria-label` that changes per step and a
   `<details>` data table generated from the same state. `prefers-reduced-motion` disables tweens.
   Steps are focusable (`tabindex="0"`); arrow keys / PageUp / PageDown move between steps. Each
   page's `<noscript>` block states the story's key facts as text (bound with `data-fact` like
   everything else) and links to its JSON.
4. **Budgets — registered in `BUDGETS.md` before the chart engine landed; never raised after
   the fact.** Lighthouse ≥ 95 ×4 on every page; all JS under `public/js/` ≤ 20 kB gzip (and
   ≤ 40 KB unminified); CLS < 0.02 across every scroll step; each `public/data/*.json` ≤ 150 KB.
   A missed budget is reported with the exact number and cause.
5. **Every source records its licence, URL, retrieval date and SHA-256** in `data/sources/<id>.json`
   (committed). Raw downloads live in `data/raw/` (git-ignored). A source with no clear open
   licence is not used; the story says so instead.
6. **Deterministic builds.** `storydata build` on the same raw files gives byte-identical JSON
   (tested on fixtures; checked locally against the committed files and raw SHA-256s).

## Data contract — `public/data/<id>.json`

```json
{
  "id": "grid",
  "title": "India's grid",
  "x": "month",
  "sources": [
    {"name": "Ember monthly electricity data", "url": "https://...", "licence": "CC BY 4.0",
     "licence_url": "https://...", "retrieved": "2026-10-20", "sha256": "...", "bytes": 70337486}
  ],
  "series": {
    "solar": {"label": "Solar", "unit": "TWh", "values": [["2019-01", 3.21], ["2019-02", 3.40]]}
  },
  "facts": {
    "solar_share_2025": {"value": 0.0912, "display": "9.1%", "what": "solar share of generation, calendar 2025"}
  }
}
```

- `x` is `"month"` (`YYYY-MM`), `"year"` (`YYYY`) or `"day"` (`YYYY-MM-DD`). All series in one
  file share the same x grid, in ascending order, same length. Missing values are `null`.
- Series keys and fact keys are `snake_case`. `display` is exactly the text the page shows.
- `storydata.common.validate_story()` enforces all of this; `write_story()` calls it.

## Chart engine — `public/js/chart/`

```js
import { createChart } from "./chart/index.js";
const chart = createChart(containerEl, { xType: "month", height: 420 });
chart.update(state, { duration: 600 });   // tweens from the current state
chart.destroy();
```

`state`:

```js
{
  mode: "lines" | "stacked" | "share",        // share = stacked, normalised to 100%
  x: { domain: ["2019-01", "2026-06"] },       // optional; default = data extent
  y: { domain: [0, 200], label: "TWh", format: "num" | "pct" | "int" }, // domain optional
  series: [{ key: "solar", label: "Solar", values: [["2019-01", 3.2], ...],
             emphasis: "focus" | "normal" | "muted" }],
  annotations: [{ x: "2025-05", y: 18.4, text: "Record month" }],
  rules: [{ y: 60, text: "WHO-style guideline" }],
  description: "Solar generation rose from ... (aria text for this step)"
}
```

- Series are coloured by CSS: class `series series--<key>`, colour from `--c-<key>` (fallback
  palette for unknown keys). Lines break on `null`. Lines are labelled at their right end; no
  legend box.
- Transitions tween numbers (y values, domains), never SVG path strings.
- `renderTable(state)` returns a `<table>` for the `<details>` fallback.

## Page skeleton — `public/<id>.html`

```html
<body data-story="grid">
  <header class="story-head">…title, dek, byline…</header>
  <main class="scrolly">
    <figure class="scrolly__graphic" id="chart"></figure>  <!-- the engine adds its own hidden live region -->
    <div class="scrolly__steps">
      <section class="step" tabindex="0"><div class="step__card"><h2>…</h2>
        <p>… <span data-fact="grid.solar_share_last">11.0%</span> …</p></div></section>
      …one .step per chart state…
    </div>
  </main>
  <footer class="story-foot">…sources, licence, method…</footer>
  <script type="module" src="js/main.js"></script>
</body>
```

`js/main.js` reads `data-story`, fetches `data/<id>.json`, imports `js/stories/<id>.js`, whose
default export is `(data) => state[]` (one state per `.step`, same order), and wires the scroller
(`js/scrolly.js`, IntersectionObserver at mid-viewport) to `chart.update`.

## Commands

```bash
uv sync
uv run storydata fetch grid      # download raw data, record SHA-256 in data/sources/grid.json
uv run storydata build grid      # raw -> public/data/grid.json
uv run storydata check           # numbers in the HTML == facts in the JSON
uv run pytest
npm ci
npm test                         # chart engine unit tests (node --test)
npm run validate                 # html-validate
npm run lhci                     # Lighthouse CI
npm run cls                      # layout shift across every scroll step
npm run acceptance               # keyboard, reduced motion, 375 px
```

Serve locally with `uv run python -m http.server -d public 8000` (ES modules need http, not file://).

## Acceptance criteria

- [ ] Three stories, each with ≥ 6 steps, real data, sources and licences in the footer
- [ ] Every prose number bound to a fact; `storydata check` green
- [ ] Chart engine unit-tested; zero runtime dependencies
- [ ] Lighthouse ≥ 95 on all categories for all four pages; html-validate clean
- [ ] Budgets met; works at 375 px width; reduced-motion respected
- [ ] Runs from a clean clone using only the documented steps
