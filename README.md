# scrollytelling

> Three scroll-driven data stories about India, drawn by a hand-built vanilla-JS chart engine.

[![CI](https://github.com/Prithv122/scrollytelling/actions/workflows/ci.yml/badge.svg)](https://github.com/Prithv122/scrollytelling/actions/workflows/ci.yml)

**Live demo:** https://prithv122.github.io/scrollytelling/ (GitHub Pages, published by `.github/workflows/deploy.yml` only after the CI workflow has passed on `main`)
**Stack:** HTML, CSS and vanilla ES modules for the site (no chart library, no framework, no build step); Python 3.13 + `uv` (`httpx`, `polars`) for the data pipeline; `pytest`, `ruff`, `node --test`, `html-validate`, Lighthouse CI and headless Chrome (`puppeteer`) for checks

---

## 1. The problem

Data stories usually fail in one of two ways. The chart library is heavier than the story it draws, or the prose quotes numbers that were typed by hand and drift away from the data after the next refresh.

This repo is a small answer to both. It publishes three scroll-driven stories about India, each one a question a general reader would ask:

| Story | Question | Data |
|---|---|---|
| `grid` | Solar grew fast, but did coal generation actually fall? | Ember monthly electricity data |
| `heat` | Are the big metros getting more very hot days? | ERA5-Land reanalysis via Open-Meteo, 1980–2025 |
| `air` | What is the yearly PM2.5 (fine particle) cycle, and how does Delhi compare with four other metros? | U.S. embassy and consulate monitors, via AirNow |

Every chart is drawn by one small SVG engine (734 lines of JavaScript, plus 120 lines of story modules; 16,727 B gzip for all of it, under the 20 kB budget). Every number a reader sees in a page, years and number words included, is generated from the data and checked by a test that fails when the two disagree; direction words ("rose", "fell", "highest") are guarded by per-story tests that read the committed data. Where the data cannot support a claim, the story has a step saying so, and the conclusions are worded to match: "no clear rise", not "no rise".

## 2. The data

Raw downloads are about 121 MB and are not committed (`data/raw/` is git-ignored). Each story is reduced to one small JSON file in `public/data/`, which is committed. Each source's URL, licence, retrieval date and SHA-256 are recorded in `data/sources/<story>.json`.

| Source | URL | Licence | Size (raw) | Coverage |
|---|---|---|---|---|
| Ember, Monthly Electricity Data (long-format CSV) | Recorded source: the CSV, `https://storage.googleapis.com/emb-prod-bkt-publicdata/public-downloads/monthly_full_release_long_format.csv` (`CSV_URL` in `src/storydata/stories/grid.py`); dataset page: https://ember-energy.org/data/monthly-electricity-data/ | CC BY 4.0 | 70,337,486 B, 1 file | India's rows; the story uses 2019-01 to 2026-05 (89 months) |
| Open-Meteo Historical Weather API, `models=era5_land`, daily `temperature_2m_max` | https://open-meteo.com/en/docs/historical-weather-api | CC BY 4.0 (Open-Meteo terms: free for non-commercial use) | 2,421,790 B, 8 files (one per city) | Delhi, Mumbai, Kolkata, Chennai, Bengaluru, Hyderabad, Ahmedabad, Nagpur; daily, 1980-01-01 to 2025-12-31; 0 missing days |
| AirNow embassy archive, hourly PM2.5 (U.S. Department of State and U.S. EPA) | https://files.airnowtech.org/airnow/EmbassyHistorical/ | Public domain (U.S. Government work, 17 U.S.C. 105) | 48,209,222 B, 59 files (one per city and year) | New Delhi, Mumbai, Kolkata, Chennai, Hyderabad; files from 2015, monthly series Jan 2016 to Aug 2026 (128 months) |

Compiled files: `public/data/grid.json` 16,474 B, `heat.json` 61,234 B, `air.json` 47,135 B.

**Licences in this repo.** The MIT licence in `LICENSE` covers the code. The data files derived from the sources (`public/data/*.json`, `data/sources/*.json`) keep their sources' terms: CC BY 4.0 for the Ember and Open-Meteo / ERA5-Land material (with the attribution and the changes made stated on each page), public domain for the AirNow material.

Things to know before reading any number:

- **Heat is reanalysis, not thermometers.** ERA5-Land is a weather model steered by observations, on a grid of about 9 km. Each city is one point. No station records were used.
- **Air is one monitor per city, and preliminary.** AirNow readings are not the validated figures regulators use. Mumbai and Kolkata have no monthly averages after February 2025. Yearly figures need all twelve months, so 2019 and 2022 are left out of the yearly comparison.
- **Grid data is monthly energy.** It cannot show the evening peak. The last full calendar year is 2025. "Clean" means non-fossil: solar, wind, hydro, nuclear, bioenergy and other renewables.
- **A UPI-versus-cash chapter was planned and dropped.** No openly licensed source exists (see decision table).

## 3. Architecture

```mermaid
flowchart LR
    subgraph raw["Raw sources (data/raw, git-ignored)"]
        E["Ember CSV"]
        O["Open-Meteo ERA5-Land JSON"]
        A["AirNow hourly CSV"]
    end
    E --> F
    O --> F
    A --> F
    F["storydata fetch<br/>records URL, licence, SHA-256<br/>in data/sources"] --> B["storydata build<br/>clean, aggregate, compute facts<br/>validate contract, LF-only output"]
    B --> J["public/data/*.json<br/>series + facts"]
    J --> C["storydata check<br/>runs in pytest and CI"]
    H["public/*.html<br/>prose with data-fact spans"] --> C
    J -. "fetch" .-> M["js/main.js"]
    H -. "data-story" .-> M
    M --> S["js/stories/*.js<br/>one chart state per step"]
    S --> G["js/chart<br/>SVG chart engine"]
    M --> R["js/scrolly.js<br/>IntersectionObserver + keys"]
    R -->|"active step"| G
```

- **Pipeline (`src/storydata/`).** `fetch` downloads and hashes. `build` reduces to a JSON document of shared-grid series plus named facts (`value`, `display`, `what`). `common.validate_story()` enforces the contract on every write and refuses any file over 150 KB. `build` also refuses a raw file whose SHA-256 differs from the one recorded when it was fetched. Output is written with LF line endings so the bytes are the same on every OS. The "retrieved" date in each footer is a bound fact read from the source record, and re-fetching air files whose hash is unchanged keeps their original retrieval date.
- **Prose binding.** Every number a reader sees in a page's body (header, steps, `<noscript>`, footer, and the `aria-label`, `title` and `alt` attributes) sits in an element such as `<span data-fact="grid.solar_mult">4.3x</span>`. Years the data decides, method constants (thresholds, block size, resample count) and number words ("five", "twice") count as numbers too. The only unbound numbers are citations and identifiers inside `data-ref` or `<code>` (a licence name, a statute, a DOI, a URL) and the fixed terms PM2.5 and µg/m³. `storydata check` fails on a text that differs from the fact's `display`, on an unknown key, and on any digit or number word outside such an element. The numbers are plain HTML text, so they are present with JavaScript off, and the `<noscript>` block restates the key facts the same way. The check guards numbers, not wording: direction words are guarded by claims tests per story.
- **Cover pictures (`scripts/draw_covers.py`).** The three pictures on the front page are drawn from `public/data/*.json`, and a test fails if a committed picture no longer matches the data.
- **Front end (`public/js/`).** `main.js` reads `data-story`, fetches `data/<id>.json` and imports `stories/<id>.js`, which turns the data into one chart state per step. `scrolly.js` activates the step that crosses a trigger line (0.5 of the viewport, 0.8 on narrow screens) and handles arrow and page keys. `chart/` holds scales, ticks, stacking, shapes, a tween that interpolates numbers, and the data table behind each chart.
- **Accessibility.** Each chart has an `aria-label` that changes per step, a hidden polite live region that carries the same per-step description for screen readers, and a `<details>` data table built from the same state. `prefers-reduced-motion` turns tweens off. Steps are focusable.

## 4. Key decisions & tradeoffs

| Decision | Chose | Over | Why |
|---|---|---|---|
| Chart rendering | Hand-built SVG engine, vanilla JS | A chart library (D3 or similar) | A library would take most of the 20 kB gzip JS budget, and the stories need only lines, stacks and shares. The whole site ships 16,727 B gzip. The cost is that scales, ticks and the data table are mine to test (54 `node --test` tests). |
| Data delivery | Prebuilt JSON from a Python pipeline | CSV parsed in the browser | The earlier brief for this project chose CSV. The sources are tens of MB (Ember is 70 MB), so the browser would download far more than it draws. The pipeline reduces them to 16 to 61 KB each. The three-story design superseded that brief on 2026-10-20. |
| Where numbers live | Facts bound in HTML text with `data-fact`, checked in CI, for every number in the body (years, number words and attributes included) | Numbers injected into the page by JavaScript | The text works without JavaScript, can be read by crawlers and screen readers, and a mismatch fails a test instead of shipping. The cost is that prose is hand-written around the numbers; if a refresh changes a fact's meaning, the check fails loudly and the sentence needs editing. Wording ("rose", "fell") is not covered by the number check, so each story has claims tests that read the committed JSON. |
| Series layout | One shared x grid per story file, `null` for gaps | Separate x arrays per series | Series line up by index, stacking is trivial, and the contract is easy to validate. Missing months break the line instead of being invented. |
| Animation | Tween numbers (y values, domains) | Tween SVG path strings | Interpolating path strings between differently shaped paths gives wrong in-between shapes. Interpolating numbers and redrawing keeps every frame a valid chart. A `null` snaps instead of inventing a value. |
| Heat trend method | Theil–Sen slope; 95% moving-block bootstrap interval (blocks of 5 years, 2,000 resamples, fixed seed) as the stated rule: a rise or fall only if the interval excludes zero; Sen's rank-based interval (years treated as independent) shown as a second view; series with a hot day in fewer than 50% of years not tested | OLS slope and its p-value; a single interval reported as the answer | Yearly counts have freak years, and Theil–Sen resists them. Block resampling is the cautious option for correlated years, but the measured lag-1 autocorrelation of the detrended counts is small (−0.19 to +0.23), so I do not claim autocorrelation justifies it. The rule was chosen when the analysis was written and kept after the results came in; it was not independently pre-registered. The second interval was added after the results and the rule was not changed to fit it. The method matters for falls (1 under the block interval, 4 under Sen's) and not for rises (0 under both). With 12 tests, about 0.6 false flags are expected (46% chance of at least one), so the story hedges even the falls. Mann–Kendall p-values are reported but do not decide the call. |
| A planned UPI chapter | Dropped the UPI chapter; added `heat` | A scraped UPI dataset | No openly licensed, keyless source exists: NPCI is behind a bot wall, the RBI site is "All Rights Reserved", and data.gov.in holds annual figures only. A source with no clear licence is not used. |
| Air data source | AirNow embassy archive (yearly files per city, no key) | OpenAQ | OpenAQ needed about 365 daily files per city-year. AirNow gives one keyless file per city-year, with a clear public-domain basis. The cost is one monitor per city. |
| Air versus the limits | Count days (a day counts with at least 18 of 24 valid hours) against the 24-hour standards: Delhi 2,132 of 3,735 days above India's 60 µg/m³, 63 days at or below the WHO's 15 | Comparing monthly means with the 24-hour limits | The limits are daily, and a monthly mean is not a daily reading. Counting days compares like with like. It also keeps the WHO result honest: the guideline is met on a few days (63, 1.7%), not never. The lines on the monthly chart are drawn for scale only. |
| Air over time | Show the highest year, the band the later years stay in, the two missing years and a hedged Theil–Sen line | A start-to-end percentage as the headline | 2016 is the highest year, so "22% lower" against it is a comparison with one peak. From 2017 the yearly means stay between 89 and 107 µg/m³ with no clear direction, and 8 years with two gaps (2019 and 2022) cannot establish a trend. |
| Grid arithmetic | Added TWh and shares of growth computed from the whole-TWh numbers shown on the page | Computing them from unrounded data | A reader who subtracts the printed numbers gets the printed answer (solar +158, coal +285, total +489; shares 32.3% and 58.3%). Other percentages use unrounded data. |
| Phone layout | Opaque sticky chart on top; step cards slide under it; trigger line at 0.8 of the viewport | Translucent cards over a full-screen chart | Cards that covered the chart hid the thing the step was talking about. Now the chart is always uncovered and the active step is always visible (checked at 375 px). |

## 5. Results

### 5a. What each story found

All numbers below are copied from the `facts` displays in `public/data/*.json`. The conclusions are deliberately hedged: where the data cannot carry a claim, the story says "no clear change" rather than "no change".

**Grid: India's electricity, 2019 to 2025 (data ends May 2026)**

- Total generation grew from 1,380 TWh to 1,869 TWh (up 35.5%).
- Solar generation grew from 48 TWh to 206 TWh, **4.3x**. Its share of generation went from 3.4% to 11.0%.
- Coal rose over the period: 999 TWh to 1,284 TWh, **up 28.6%**, with dips in 2020 and 2025. Of the 489 TWh of added electricity, coal supplied 285 TWh (58.3%) and solar 158 TWh (32.3%). The added amounts and the shares of growth are computed from the whole-TWh numbers the page shows, so a reader's subtraction matches.
- Coal did dip in 2025, down 3.3% (1,328 to 1,284 TWh), but January to May 2026 was up 1.7% on a year earlier while total generation grew 6.0%.
- Coal's share fell from 72.4% to 68.7% while its volume rose. The clean share ("Clean (non-fossil)": solar, wind, hydro, nuclear, bioenergy and other renewables) went from 24.1% to 29.9%.
- Across June to September 2025 the clean share was 35.5% and coal's 62.9%; in the other months 26.8% and 71.8%.
- Caveat: the data is monthly energy, so it cannot show the evening peak. 2025 is the last full year; 2026 comparisons cover part of a year.

**Heat: eight metros, 1980 to 2025**

- Delhi averaged 34.2 days a year at or above 40 °C, but the count swings from 63 (2010) to 10 (2020).
- Mean days a year at or above 35 °C: Ahmedabad 116.1 (most), Delhi 94.8, Chennai 82.7, Bengaluru 5.9 (fewest). Mumbai and Bengaluru never reach 40 °C in any year.
- Which city is hottest depends on the season. Pre-monsoon, Nagpur leads at 38.8 °C (Ahmedabad 37.8 °C), the only clear call. In the other three seasons the leader's margin is at most 0.3 °C, which the story treats as near ties.
- Of 16 city-and-threshold series, 12 are testable. Four are too sparse (a hot day in fewer than 50% of years): Mumbai, Kolkata, Chennai and Bengaluru at 40 °C.
- **No clear rise in any series, under either interval method (0 rises).**
  - Under the stated rule (95% moving-block bootstrap interval of the Theil–Sen slope): 0 rises, **1 fall (Delhi at 40 °C: −3.3 days per decade, interval −5.7 to −0.7)** and 11 no clear change. In 2 of those 11 the interval ends exactly at zero from below (Chennai at 35 °C, Hyderabad at 40 °C).
  - Under Sen's rank-based interval, which treats years as independent: 0 rises, **4 falls** (Chennai ≥35 °C, Nagpur ≥35 °C, Delhi ≥40 °C, Hyderabad ≥40 °C) and 8 no clear change.
  - Only Delhi at 40 °C is a fall under both. So the count of falls is 1 to 4 depending on the method; the count of rises is 0 under both.
  - Three tested series have a late-period mean (2006–2025) above the early one (1980–1999): Mumbai, Kolkata and Bengaluru at 35 °C. The intervals are too wide to say those drifts are real. Mumbai at 35 °C is the closest to a rise (independent-years interval 0.0 to +1.6 days per decade, touching zero).
  - Mann–Kendall flags 5 series at p < 0.05, and none of them is upward.
- Multiple testing: with 12 tests at 95%, about 0.6 false flags are expected and the chance of at least one is 46%, so even the falls deserve caution.
- The block bootstrap is described as the cautious choice for correlated years. The measured lag-1 autocorrelation of the detrended yearly counts is small (−0.19 to +0.23), so autocorrelation does not by itself justify it.
- The decision rule was chosen when the analysis was written and kept after the results came in; it was not independently pre-registered. The second interval was added after the results, to show how much the method matters, and the rule was not changed to fit it.
- Caveat: this is a reanalysis on a grid of about 9 km, one point per city, with no station records and no humidity. The result is "this data shows no clear rise", not "heat is not a problem". "No clear change" is absence of evidence, not evidence of no change.

**Air: PM2.5 at five U.S. mission monitors, January 2016 to August 2026**

- Delhi's monthly mean peaks in winter (November 216, December 201, January 198 µg/m³ on average) and bottoms out in August (29 µg/m³). Winter (November to January, 205) is **6.1x** the monsoon (July to September, 33).
- Counted day by day against the 24-hour limits (a day counts with at least 18 of its 24 hours valid): of Delhi's 3,735 counted days, 2,132 (57%) averaged above India's 24-hour standard (60 µg/m³), and 63 (1.7%) were at or below the WHO's 24-hour guideline (15 µg/m³). Monthly means are not compared with daily limits; the lines on the monthly chart are for scale only.
- In the 97 months where all five monitors have a mean, Delhi is highest in 79. Kolkata is highest in 15, 10 of them in January or February. A typical December: Delhi 200, Kolkata 167, Mumbai 91, Hyderabad 80, Chennai 53 µg/m³.
- Delhi's yearly averages (8 calendar years with all twelve monthly means; 2019 and 2022 are missing months and left out): the highest is 2016 at 118 µg/m³ and the latest is 2025 at 92 µg/m³ (22% lower than 2016 alone). From 2017 on, the yearly averages stay between 89 and 107 µg/m³ with no clear direction, and 2025 sits inside that range. The lowest, 89 in 2020, was the year of the COVID-19 lockdowns. A Theil–Sen line over the 8 years falls by 1.9 µg/m³ a year, which with 8 points and two gaps does not establish a trend.
- The 10 complete winters range from 183 to 233 µg/m³ with no steady direction (first 209, latest 200).
- Caveats: one monitor per city, AirNow data is preliminary and not the validated figures regulators use, coverage is 83% to 98% of months by city, and 8 full years and 10 winters cannot separate policy from weather.

### 5b. Engineering results

Registered in `BUDGETS.md` before the chart engine was written and never raised afterwards. Measured on 2026-10-20 (Windows 11, Node 24, Chrome for Testing from puppeteer 25.9.0).

| Metric | Budget | Measured | Notes |
|---|---|---|---|
| Lighthouse, 4 pages × 4 categories | ≥ 95 each | 100 / 100 / 100 / 100 on all four pages | Lighthouse 12.6.1, mobile form factor with simulated throttling, median of 3 runs per page |
| JavaScript shipped | ≤ 20 kB gzip (≤ 40 KB raw) | 16,727 B gzip; 39,888 B raw | The raw guard has 112 B left |
| Layout shift (CLS) | < 0.02 over a full scroll | 0 on all four pages at 1350 px and 375 px | An injected 200 px shift reads 0.239, so the measurement is live |
| Story data | ≤ 150 KB per file | grid 16,474 B; heat 61,234 B; air 47,135 B | The build refuses to write a larger file |
| Prose numbers | 100% bound to facts | Every prose number matches the data | `uv run storydata check`; also a pytest |
| Narrow screens | No horizontal scroll at 375 px; chart and active step both visible | Passes on all three stories | Also covers keyboard steps and reduced motion; a run with reduced motion off fails it |
| Tests | — | 162 `pytest` tests, 54 `node --test` tests, all passing | Runtime dependencies in the site: 0 |

## 6. How to run

Tests and the site do not need the raw downloads, because `public/data/*.json` is committed. The suite is 162 `pytest` tests and 54 `node --test` tests.

```bash
git clone https://github.com/Prithv122/scrollytelling.git
cd scrollytelling
uv sync
uv run pytest
uv run storydata check
npm ci
npm test
npm run validate
```

Serve the site (ES modules need http, not `file://`) and open http://localhost:8000:

```bash
uv run python -m http.server -d public 8000
```

Browser checks (they start their own local server and a headless Chrome). puppeteer downloads
Chrome in its install step; npm 11 skips install scripts by default, so on Node 24 run
`npx puppeteer browsers install chrome` once first:

```bash
npm run lhci
npm run cls
npm run acceptance
```

To rebuild the data from the sources (optional; downloads about 121 MB in total):

```bash
uv run storydata fetch grid     # Ember CSV, about 70 MB
uv run storydata fetch heat     # 8 Open-Meteo JSON files, about 2.4 MB
uv run storydata fetch air      # 59 AirNow CSV files, about 48 MB
uv run storydata build          # raw -> public/data/*.json (all three stories)
uv run storydata check          # prose numbers == facts
```

`fetch` and `build` take an optional story name and run all three when none is given. `build` refuses a raw file whose SHA-256 differs from the one recorded by `fetch`, so edited or stale downloads cannot slip through. A rebuild from the same raw files gives byte-identical JSON. A rebuild after the sources refresh can change facts, and `check` then fails until the affected prose is updated.

## 7. What I'd change at 100× scale

- **Refresh on a schedule, with alarms.** Today `fetch` is manual. At scale I would run it on a schedule, compare each file's SHA-256 with the recorded one, and on a change rebuild and run `check` automatically. Direction words ("rose", "fell") are guarded only by the claims tests, so a refresh that flips a conclusion fails those tests as well as the number check. A changed fact makes the prose check fail loudly, so the alert is "a human should re-read step 3", not a silent wrong sentence.
- **Template the prose.** The sentences are hand-written around fixed facts. If a refresh flips a conclusion (coal rising to falling), the words need to adapt too. I would move steps to templates with conditional wording and keep the same check.
- **Canvas past about 10,000 points.** SVG is right for 46 to 128 points per series. A daily series, or many series, needs Canvas or a downsampling step in the pipeline.
- **Station data for heat.** The honest next step for the heat story is India Meteorological Department station records for the same cities, plus a humidity-based measure (wet-bulb temperature), then a comparison against the reanalysis.
- **More monitors per city for air.** One monitor per city is the story's largest limit. Several monitors, validated rather than preliminary data, and a documented averaging rule would turn a monitor's line into a city's.
- **Pre-register the analysis plan.** The heat decision rule was chosen when the analysis was written and kept after the results came in, which is not the same as pre-registration. At scale I would commit the plan (rule, thresholds, intervals) in a dated commit before the data is fetched, so anyone can verify the order.
- **Air y-domain.** The grid and heat stories compute their y-domains from the data, and a test checks that every step's domain covers its data with headroom. The air story still sets a fixed domain (0 to 320 µg/m³), guarded by a test, and should compute it too once the data refreshes.

---

## References

- Ember, *Monthly Electricity Data*, CC BY 4.0: https://ember-energy.org/data/monthly-electricity-data/ (the recorded download is the long-format CSV named in `CSV_URL` in `src/storydata/stories/grid.py`)
- Open-Meteo, *Historical Weather API*, CC BY 4.0: https://open-meteo.com/en/docs/historical-weather-api
- Muñoz Sabater, J. (2019), *ERA5-Land hourly data from 1950 to present*, Copernicus Climate Change Service (C3S) Climate Data Store, doi:10.24381/cds.e2161bac. Generated using Copernicus Climate Change Service information.
- U.S. Department of State and U.S. EPA, *AirNow embassy archive*: https://files.airnowtech.org/airnow/EmbassyHistorical/
- WHO global air quality guidelines 2021 (PM2.5: 5 µg/m³ annual, 15 µg/m³ 24-hour).
- India National Ambient Air Quality Standards, 2009, Central Pollution Control Board (PM2.5: 40 µg/m³ annual, 60 µg/m³ 24-hour).
- Sen, P. K. (1968), "Estimates of the regression coefficient based on Kendall's tau", *Journal of the American Statistical Association* 63; Kendall, M. G. (1975), *Rank Correlation Methods* (Mann–Kendall trend test).
- Scrollytelling pattern: the IntersectionObserver "step" approach popularised by Russell Goldenberg's Scrollama. Consulted for the pattern only; no code from it is used.
