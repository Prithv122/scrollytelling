# Interview Q&A — scrollytelling

Five questions I expect about this project, with the answers I would give.

---

## 1. Why build a chart engine instead of using D3?

**Short answer:** the stories need three chart types, and I wanted the whole page to stay under a 20 kB JavaScript budget with nothing to download besides my own code.

The three stories need lines, stacked areas and 100% stacked areas, with labels at the line ends, a few annotations and rule lines. That is scales, ticks, a stack calculation, path building and a tween. I wrote those as small modules in `public/js/chart/` (about 600 lines in total) and unit-tested them with `node --test`: 51 tests, no dependencies. The whole site, including the scroller and the story modules, ships 15,941 B gzip against a 20 kB limit.

The second reason is a design one. The chart changes between scroll steps. I tween numbers (y values and domains) and redraw, instead of tweening SVG path strings, so every frame is a valid chart and a gap in the data stays a gap. Owning the engine made that rule easy to enforce.

**What it costs me:** I maintain the code and had to test the scales and the data table myself. If the stories needed maps, brushing or thousands of points, I would use a library or Canvas. I would not call the engine a general replacement for D3; it is the smallest thing that does these three stories.

## 2. How do you guarantee the text matches the data?

**Short answer:** no number in the prose is typed by hand, and a test fails if one is wrong.

The pipeline writes each story's numbers as named facts in `public/data/<story>.json`, each with a `value` and the exact `display` string the page should show, produced by one set of formatters. In the HTML, every number sits in an element like `<span data-fact="grid.solar_mult">4.3x</span>`. `storydata check` parses every page and fails on three things: text that differs from the fact's `display`, a key that does not exist, and any digit in a step's text outside such an element (four-digit years are allowed). It runs as a pytest and as its own CI step.

Two details I like. First, the numbers are plain text in the HTML, so they are there without JavaScript, and the `<noscript>` block restates the key facts the same way. Second, the check can fail: its own tests feed it a wrong display, an unknown key and a hand-typed number, and expect each to be caught.

**The limit:** the check guards numbers, not wording. If a refresh flips a conclusion, say coal starts falling, the check fails on the numbers, but the sentence "coal did not fall" still has to be rewritten by me. That is why the README lists prose templating as a next step.

## 3. The heat analysis found no rise. Heatwaves are in the news. How is that possible?

**Short answer:** the data and the question are narrower than the headlines, and the story says so.

What I measured is days a year with a daily maximum at or above 35 °C or 40 °C, in eight metros, from 1980 to 2025, using ERA5-Land. Under my rule, 14 testable series gave 0 rises, 1 fall (Delhi at 40 °C: −3.3 days per decade, interval −5.7 to −0.7) and 13 with no clear change.

Why that can sit alongside the news:

- **Reanalysis is not thermometers.** ERA5-Land is a weather model steered by observations, on a grid of about 9 km. A city is one point in one cell. Urban heat and model bias in daily maxima are not captured, and I did not fetch station records, so I cannot say how big the gap is.
- **Tmax days are one measure.** A hot day with high humidity is more dangerous than a dry one at the same temperature. My counts ignore humidity, so a wet-bulb analysis could look different.
- **Headlines are about records and spells,** not counts of days over a fixed line across 46 years. A record can be broken without the yearly count rising.
- **The decision rule is strict on purpose.** I fixed it in the code before seeing results: a rise or fall only if the 95% interval of the Theil–Sen slope lies wholly on one side of zero. A textbook interval that treats years as independent is narrower and would call more series falls, and still no rise; I report the stricter block-bootstrap rule because yearly counts are autocorrelated.

**What would change my mind:** India Meteorological Department station highs for the same cities showing a rise, a humidity-based measure showing one, or several points per city disagreeing with the single point. The story's last step lists exactly those three. The honest claim is "this reanalysis shows no rise in very hot days in these cities", not "heat is not getting worse".

## 4. How did you handle licensing?

**Short answer:** a source without a clear open licence is not used, and the story says so.

Every source records its URL, licence, retrieval date and SHA-256 in `data/sources/<story>.json`, and each page's footer states the licence and what I changed.

- **UPI chapter dropped.** I planned a UPI-versus-cash story. I could not find an openly licensed source: NPCI sits behind a bot wall, the RBI site says "All Rights Reserved", and data.gov.in has annual figures only. I did not scrape it. I replaced the chapter with the heat story.
- **Ember (grid):** CC BY 4.0. The footer links the licence and states the changes: India's rows only, summed and divided into shares.
- **Open-Meteo (heat):** CC BY 4.0, with its terms (free for non-commercial use) linked, plus the Copernicus attribution for ERA5-Land and its citation (Muñoz Sabater 2019, doi:10.24381/cds.e2161bac).
- **AirNow (air):** files from the U.S. Department of State and EPA, which are U.S. Government works and public domain under 17 U.S.C. 105. The archive has no separate licence page, so the footer says that and gives the statute as the basis. I also chose AirNow over OpenAQ on practical grounds: one keyless file per city-year instead of about 365.

The raw files are not committed. The compiled JSON files are, and each is small.

## 5. How did you hit CLS 0 and the JavaScript budget on a scroll-driven page?

**Short answer:** register the budgets first, make the layout stable by construction, and measure in a way that can fail.

- **Budgets before code.** `BUDGETS.md` was committed before the chart engine: Lighthouse ≥ 95 in all four categories, JS ≤ 20 kB gzip, CLS < 0.02, data ≤ 150 KB per file. I did not raise a limit after measuring. Tests enforce the JS size (gzip per file, summed) and the data size.
- **JS size.** No library and no framework: 15,941 B gzip across 14 modules. A raw-size guard at 40 KB stops the code growing in ways gzip hides.
- **CLS.** The chart is a sticky element with a fixed height rule, the data is fetched once, and steps change the chart's contents, not the layout around it. On phones the chart is opaque and on top, and the steps are sized to the space below it, so nothing moves when a step activates.
- **Measuring it so it can fail.** `npm run cls` drives headless Chrome through every step on all four pages at 1350 px and 375 px and sums `layout-shift` entries that did not follow user input. It reads 0 everywhere. To check the tool, I inject a 200 px shift and confirm it reads 0.239. Lighthouse alone would not catch shifts that happen halfway down a page, which is why the scroll run exists.
- **Lighthouse.** 100 in every category on `index`, `heat` and `air`, and 99 / 100 / 100 / 100 on `grid`, in mobile mode with simulated throttling (median of 3 runs). Mobile is the stricter setting; the budget text originally said "desktop" and I corrected the wording, not the limit.

**What I would watch:** a data refresh can change fact text and therefore line lengths, so CLS should be re-measured after any refresh.

---

## 30-second pitch

Data stories either ship a heavy chart library or quote numbers that drift from the data. I built three scroll-driven stories about India's power grid, heat and air quality with a small hand-written SVG chart engine, and a Python pipeline that turns 121 MB of open data into three JSON files of 16 to 52 KB. Every number in the text is generated from that data and checked by a test, so a mismatch fails CI. The site ships 15,941 B of JavaScript, scores 99 to 100 in Lighthouse on every page, and has a layout shift of 0.
