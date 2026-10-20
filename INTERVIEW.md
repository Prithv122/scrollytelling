# Interview Q&A — scrollytelling

Five questions I expect about this project, with the answers I would give.

---

## 1. Why build a chart engine instead of using D3?

**Short answer:** the stories need three chart types, and I wanted the whole page to stay under a 20 kB JavaScript budget with nothing to download besides my own code.

The three stories need lines, stacked areas and 100% stacked areas, with labels at the line ends, a few annotations and rule lines. That is scales, ticks, a stack calculation, path building and a tween. I wrote those as small modules in `public/js/chart/` (about 600 lines in total) and unit-tested them with `node --test`: 54 tests, no dependencies. The whole site, including the scroller and the story modules, ships 16,727 B gzip against a 20 kB limit.

The second reason is a design one. The chart changes between scroll steps. I tween numbers (y values and domains) and redraw, instead of tweening SVG path strings, so every frame is a valid chart and a gap in the data stays a gap. Owning the engine made that rule easy to enforce. It also let me fix two things a library would have hidden from me: a step that changes the y-axis unit now snaps the axis instead of tweening between two scales, and labels that would be pushed off the chart are spaced closer and joined to their point by a thin line.

**What it costs me:** I maintain the code and had to test the scales and the data table myself. The raw-size guard (40 KB unminified) now has only 112 B of headroom, so the next engine change means trimming code, not raising the limit. If the stories needed maps, brushing or thousands of points, I would use a library or Canvas. I would not call the engine a general replacement for D3; it is the smallest thing that does these three stories.

## 2. How do you guarantee the text matches the data?

**Short answer:** no number a reader sees is typed by hand, and a test fails if one is wrong. Wording is a separate problem, and I handle it with a second kind of test.

The pipeline writes each story's numbers as named facts in `public/data/<story>.json`, each with a `value` and the exact `display` string the page should show, produced by one set of formatters. In the HTML, every number sits in an element like `<span data-fact="grid.solar_mult">4.3x</span>`. `storydata check` parses the whole body of every page (header, steps, `<noscript>`, footer, and the `aria-label`, `title` and `alt` attributes) and fails on three things: text that differs from the fact's `display`, a key that does not exist, and any digit or number word outside such an element. Years the data decides are facts too, and so are method constants like thresholds and resample counts. The only unbound numbers are citations and identifiers inside `data-ref` or `<code>`: a licence name, a statute, a DOI. It runs as a pytest and as its own CI step.

Two details I like. First, the numbers are plain text in the HTML, so they are there without JavaScript, and the `<noscript>` block restates the key facts the same way. Second, the check can fail: its tests feed it a wrong display, an unknown key, a hand-typed number, a hand-typed year, a number word and a number in an attribute, and expect each to be caught.

**The limit:** the check guards numbers, not wording. The first version only scanned step text and exempted years, and an independent review showed what that let through (see question 4). Direction words ("rose", "fell", "highest", "never") are now guarded by per-story claims tests that read the committed JSON, and if a refresh flips a conclusion, say coal starts falling, those tests fail along with the number check. But the sentence still has to be rewritten by me. That is why the README lists prose templating as a next step.

## 3. The heat analysis found no clear rise. Heatwaves are in the news. How is that possible?

**Short answer:** the data and the question are narrower than the headlines, and the story says so. I also would not say "no rise". I say "no clear rise".

What I measured is days a year with a daily maximum at or above 35 °C or 40 °C, in eight metros, from 1980 to 2025, using ERA5-Land. Of 16 city-and-threshold series, 12 had a hot day in at least half of their years and could be tested; the other four (Mumbai, Kolkata, Chennai and Bengaluru at 40 °C) are too sparse. Results:

- Under my stated rule (95% moving-block bootstrap interval of the Theil–Sen slope): 0 rises, 1 fall (Delhi at 40 °C: −3.3 days per decade, interval −5.7 to −0.7) and 11 no clear change.
- Under a second interval that treats years as independent (Sen's rank-based interval): 0 rises, 4 falls and 8 no clear change. Only Delhi at 40 °C is a fall under both, so the count of falls is 1 to 4 depending on the method. The count of rises is 0 under both.
- Three series (Mumbai, Kolkata and Bengaluru at 35 °C) have a later-period mean above the early one. The intervals are too wide to say that is real.

How I would defend the method, and where I would not:

- **The rule was not pre-registered.** I chose it when I wrote the analysis and kept it after the results came in. I do not claim it was fixed in advance, because nothing independent shows that. The second interval was added after the results to show how much the method matters, and I did not change the rule to fit it.
- **The block bootstrap is the cautious choice, not a necessity.** I measured the autocorrelation of the detrended yearly counts afterwards: it is small, −0.19 to +0.23. So I do not argue the data demanded block resampling.
- **Twelve tests is a lot.** At 95% I expect about 0.6 false flags, and the chance of at least one is 46%. So even Delhi's fall gets a caution on the page.

Why a "no clear rise" can sit alongside the news:

- **Reanalysis is not thermometers.** ERA5-Land is a weather model steered by observations, on a grid of about 9 km. A city is one point in one cell. Urban heat and model bias in daily maxima are not captured, and I did not fetch station records, so I cannot say how big the gap is.
- **Tmax days are one measure.** A hot day with high humidity is more dangerous than a dry one at the same temperature. My counts ignore humidity, so a wet-bulb analysis could look different.
- **Headlines are about records and spells,** not counts of days over a fixed line across 46 years. A record can be broken without the yearly count rising.

**What would change my mind:** India Meteorological Department station highs for the same cities showing a rise, a humidity-based measure showing one, or several points per city disagreeing with the single point. The story's last step lists exactly those three. The honest claim is "this reanalysis shows no clear rise in very hot days in these series", not "heat is not getting worse", and "no clear change" is absence of evidence, not evidence of no change.

## 4. What did the independent review catch, and what did you change?

**Short answer:** I had an independent review of the finished first version. It found overclaims in all three stories and holes in my own number check. I fixed them, wrote tests so each could not come back, and recorded the list in `NOTES.md`.

What it caught, and what I did:

- **Heat.** "No rise" became "no clear rise". My sparse-series rule let two nearly-empty series through, so 14 testable became 12. I had justified the block bootstrap by autocorrelation I had not measured; I measured it (small), added the independent-years interval as a second view (falls 1 versus 4, rises 0 under both), dropped the claim that the rule was fixed before the results, and added the multiple-testing numbers (0.6 expected false flags, 46% chance of at least one).
- **Air.** I had compared monthly averages with 24-hour limits ("77 of 125 months above India's limit"), which compares unlike things. I now count days (a day counts with at least 18 of 24 valid hours): Delhi is above India's 60 µg/m³ on 2,132 of 3,735 days (57%). The review also caught "never meets the WHO guideline": it does, on 63 days (1.7%). And "22% lower" compared the latest year with 2016, the single highest year. The story now shows that 2016 is the peak, that 2019 and 2022 are missing, and that from 2017 the yearly means stay in a band with no clear direction.
- **Grid.** The heading said coal "kept rising"; coal fell in 2020 and 2025, so it now says coal rose 28.6% with dips in those years. Added TWh were computed from unrounded data, so printed numbers did not subtract cleanly; they are now computed from the displayed whole numbers (solar +158, coal +285, total +489).
- **My own checks.** The number check scanned only step text and exempted years, so a hand-typed year or a number in the footer or an attribute passed. It now covers the whole body, years, number words and attributes. Grid and heat builds did not verify the raw files' SHA-256 against the recorded one; they do now. The deploy workflow ran in parallel with CI; it now waits for CI to pass. Smaller engineering faults: label overflow, an axis-format flash during a tween, and a live region that wrapped the whole chart.

**What I learned:** a green test suite only proves what the tests assert. The first version's tests were green while the prose overclaimed, because I had tested the numbers and not the claims. Now I write a claims test (a direction, a count, a "never") when I write the sentence, and I would commit the heat decision rule in a dated commit before fetching the data, so "decided in advance" can be shown instead of asserted. Test count went from 96 `pytest` and 51 `node --test` to 159 and 54.

## 5. How did you hit CLS 0 and the JavaScript budget on a scroll-driven page?

**Short answer:** register the budgets first, make the layout stable by construction, and measure in a way that can fail.

- **Budgets before code.** `BUDGETS.md` was committed before the chart engine: Lighthouse ≥ 95 in all four categories, JS ≤ 20 kB gzip, CLS < 0.02, data ≤ 150 KB per file. I did not raise a limit after measuring. Tests enforce the JS size (gzip per file, summed) and the data size.
- **JS size.** No library and no framework: 16,727 B gzip across 14 modules. A raw-size guard at 40 KB stops the code growing in ways gzip hides.
- **CLS.** The chart is a sticky element with a fixed height rule, the data is fetched once, and steps change the chart's contents, not the layout around it. On phones the chart is opaque and on top, and the steps are sized to the space below it, so nothing moves when a step activates.
- **Measuring it so it can fail.** `npm run cls` drives headless Chrome through every step on all four pages at 1350 px and 375 px and sums `layout-shift` entries that did not follow user input. To check the tool, I inject a 200 px shift and confirm it reads 0.239. Lighthouse alone would not catch shifts that happen halfway down a page, which is why the scroll run exists. The first measurement read 0 everywhere.
- **Lighthouse.** 100 in every category on all four pages after the review fixes (the first measurement had 99 Performance on `grid`), in mobile mode with simulated throttling (median of 3 runs). Mobile is the stricter setting; the budget text originally said "desktop" and I corrected the wording, not the limit.

**What I would watch:** a data refresh or an engine change can alter fact text, line lengths and the size of the bundle, so I re-measure CLS and Lighthouse after any change to either. The review fixes changed both, so I re-measured everything afterwards; the figures above are from that re-run.

---

## 30-second pitch

Data stories either ship a heavy chart library or quote numbers that drift from the data. I built three scroll-driven stories about India's power grid, heat and air quality with a small hand-written SVG chart engine, and a Python pipeline that turns 121 MB of open data into three JSON files of 16 to 61 KB. Every number a reader sees is generated from that data and checked by a test, so a mismatch fails CI, and the conclusions are worded to what the data supports: the heat story says "no clear rise", not "no rise". An independent review caught overclaims in my first version and holes in my own checks; I fixed them and added tests so they cannot come back. The site ships 16,727 B of JavaScript with 159 Python and 54 Node tests behind it.

## Licensing in one paragraph

Every source records its URL, licence, retrieval date and SHA-256 in `data/sources/<story>.json`, and each page's footer states the licence and what I changed. Ember (grid) is CC BY 4.0, and the recorded URL is the CSV that was downloaded. Open-Meteo (heat) is CC BY 4.0, with its terms linked and the Copernicus attribution and citation for ERA5-Land. AirNow (air) is a U.S. Government work and public domain under 17 U.S.C. 105. A UPI-versus-cash chapter was dropped because I could not find an openly licensed, keyless source (NPCI is behind a bot wall, the RBI site is "All Rights Reserved", data.gov.in has annual figures only), and I replaced it with the heat story rather than scrape something unclear. The raw files are not committed; the compiled JSON files are.
