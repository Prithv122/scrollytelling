# scrollytelling

> Three scroll-driven data stories about India, drawn by a hand-built vanilla-JS chart engine.

[![CI](https://github.com/Prithv122/scrollytelling/actions/workflows/ci.yml/badge.svg)](https://github.com/Prithv122/scrollytelling/actions/workflows/ci.yml)

**Live demo:** not deployed yet — runs locally (a GitHub Pages workflow is included in `.github/workflows/deploy.yml`)
**Stack:** HTML, CSS and vanilla ES modules for the site (no chart library, no framework, no build step); Python 3.13 + `uv` (`httpx`, `polars`) for the data pipeline; `pytest`, `ruff`, `node --test`, `html-validate`, Lighthouse CI and headless Chrome (`puppeteer`) for checks

---

## 1. The problem

Data stories usually fail in one of two ways. The chart library is heavier than the story it draws, or the prose quotes numbers that were typed by hand and drift away from the data after the next refresh.

This repo is a small answer to both. It publishes three scroll-driven stories about India, each one a question a general reader would ask:

| Story | Question | Data |
|---|---|---|
| `grid` | Solar grew fast, but did coal generation actually fall? | Ember monthly electricity data |
| `heat` | Are the big metros getting more very hot days? | ERA5-Land reanalysis via Open-Meteo, 1980–2025 |
| `air` | What is the yearly PM2.5 cycle, and how does Delhi compare with four other metros? | U.S. embassy and consulate monitors, via AirNow |

Every chart is drawn by one small SVG engine (723 lines of JavaScript, plus 103 lines of story modules; 15,941 B gzip for all of it). Every number in the text is generated from the data and checked by a test that fails when the two disagree. Where the data cannot support a claim, the story has a step saying so.

## 2. The data

Raw downloads are about 121 MB and are not committed (`data/raw/` is git-ignored). Each story is reduced to one small JSON file in `public/data/`, which is committed. Each source's URL, licence, retrieval date and SHA-256 are recorded in `data/sources/<story>.json`.

| Source | URL | Licence | Size (raw) | Coverage |
|---|---|---|---|---|
| Ember, Monthly Electricity Data (long-format CSV) | https://ember-energy.org/data/monthly-electricity-data/ | CC BY 4.0 | 70,337,486 B, 1 file | India's rows; the story uses 2019-01 to 2026-05 (89 months) |
| Open-Meteo Historical Weather API, `models=era5_land`, daily `temperature_2m_max` | https://open-meteo.com/en/docs/historical-weather-api | CC BY 4.0 (Open-Meteo terms: free for non-commercial use) | 2,421,790 B, 8 files (one per city) | Delhi, Mumbai, Kolkata, Chennai, Bengaluru, Hyderabad, Ahmedabad, Nagpur; daily, 1980-01-01 to 2025-12-31; 0 missing days |
| AirNow embassy archive, hourly PM2.5 (U.S. Department of State and U.S. EPA) | https://files.airnowtech.org/airnow/EmbassyHistorical/ | Public domain (U.S. Government work, 17 U.S.C. 105) | 48,209,222 B, 59 files (one per city and year) | New Delhi, Mumbai, Kolkata, Chennai, Hyderabad; files from 2015, monthly series Jan 2016 to Aug 2026 (128 months) |

Compiled files: `public/data/grid.json` 16,281 B, `heat.json` 51,980 B, `air.json` 41,372 B.

Things to know before reading any number:

- **Heat is reanalysis, not thermometers.** ERA5-Land is a weather model steered by observations, on a grid of about 9 km. Each city is one point. No station records were used.
- **Air is one monitor per city, and preliminary.** AirNow readings are not the validated figures regulators use. Mumbai and Kolkata have no monthly averages after February 2025.
- **Grid data is monthly energy.** It cannot show the evening peak. The last full calendar year is 2025.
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

- **Pipeline (`src/storydata/`).** `fetch` downloads and hashes. `build` reduces to a JSON document of shared-grid series plus named facts (`value`, `display`, `what`). `common.validate_story()` enforces the contract on every write and refuses any file over 150 KB. Output is written with LF line endings so the bytes are the same on every OS.
- **Prose binding.** Every number in a page's text sits in an element such as `<span data-fact="grid.solar_mult">4.3x</span>`. `storydata check` fails on a text that differs from the fact's `display`, on an unknown key, and on any digit in step text outside such an element (four-digit years excepted). Because the numbers are plain HTML text, they are present with JavaScript off, and the `<noscript>` block restates the key facts the same way.
- **Front end (`public/js/`).** `main.js` reads `data-story`, fetches `data/<id>.json` and imports `stories/<id>.js`, which turns the data into one chart state per step. `scrolly.js` activates the step that crosses a trigger line (0.5 of the viewport, 0.8 on narrow screens) and handles arrow and page keys. `chart/` holds scales, ticks, stacking, shapes, a tween that interpolates numbers, and the data table behind each chart.
- **Accessibility.** Each chart has an `aria-label` that changes per step and a `<details>` data table built from the same state. `prefers-reduced-motion` turns tweens off. Steps are focusable.

## 4. Key decisions & tradeoffs

| Decision | Chose | Over | Why |
|---|---|---|---|
| Chart rendering | Hand-built SVG engine, vanilla JS | A chart library (D3 or similar) | A library would take most of the 20 kB gzip JS budget, and the stories need only lines, stacks and shares. The whole site ships 15,941 B gzip. The cost is that scales, ticks and the data table are mine to test (51 `node --test` tests). |
| Data delivery | Prebuilt JSON from a Python pipeline | CSV parsed in the browser | The earlier brief for this project chose CSV. The sources are tens of MB (Ember is 70 MB), so the browser would download far more than it draws. The pipeline reduces them to 16 to 52 KB each. The three-story design superseded that brief on 2026-10-20. |
| Where numbers live | Facts bound in HTML text with `data-fact`, checked in CI | Numbers injected into the page by JavaScript | The text works without JavaScript, can be read by crawlers and screen readers, and a mismatch fails a test instead of shipping. The cost is that prose is hand-written around the numbers; if a refresh changes a fact's meaning, the check fails loudly and the sentence needs editing. |
| Series layout | One shared x grid per story file, `null` for gaps | Separate x arrays per series | Series line up by index, stacking is trivial, and the contract is easy to validate. Missing months break the line instead of being invented. |
| Animation | Tween numbers (y values, domains) | Tween SVG path strings | Interpolating path strings between differently shaped paths gives wrong in-between shapes. Interpolating numbers and redrawing keeps every frame a valid chart. A `null` snaps instead of inventing a value. |
| Heat trend method | Rule fixed in code before results: Theil–Sen slope, 95% moving-block bootstrap interval (blocks of 5 years, 2,000 resamples, fixed seed); a change is a rise or fall only if the interval excludes zero | OLS slope and its p-value | Yearly counts have freak years and neighbouring years are correlated. Theil–Sen resists outliers, and block resampling keeps that correlation in the interval. Fixing the rule first removes the option of picking a test after seeing the answer. Mann–Kendall p-values are reported but do not decide the call. |
| A planned UPI chapter | Dropped the UPI chapter; added `heat` | A scraped UPI dataset | No openly licensed, keyless source exists: NPCI is behind a bot wall, the RBI site is "All Rights Reserved", and data.gov.in holds annual figures only. A source with no clear licence is not used. |
| Air data source | AirNow embassy archive (yearly files per city, no key) | OpenAQ | OpenAQ needed about 365 daily files per city-year. AirNow gives one keyless file per city-year, with a clear public-domain basis. The cost is one monitor per city. |
| Phone layout | Opaque sticky chart on top; step cards slide under it; trigger line at 0.8 of the viewport | Translucent cards over a full-screen chart | Cards that covered the chart hid the thing the step was talking about. Now the chart is always uncovered and the active step is always visible (checked at 375 px). |

## 5. Results

### 5a. What each story found

All numbers below are copied from the `facts` displays in `public/data/*.json`.

**Grid: India's electricity, 2019 to 2025 (data ends May 2026)**

- Solar generation grew from 48 TWh to 206 TWh, **4.3x**. Its share of generation went from 3.4% to 11.0%.
- Coal did not fall over the period: 999 TWh to 1,284 TWh, **up 28.6%**. Coal supplied 58.4% of the added electricity and solar 32.4%.
- Coal did dip in 2025, down 3.3% (1,328 to 1,284 TWh), but January to May 2026 was up 1.7% on a year earlier while total generation grew 6.0%.
- Coal's share fell from 72.4% to 68.7% while its volume rose; the clean share went from 24.1% to 29.9%.
- Caveat: the data is monthly energy, so it cannot show the evening peak. 2025 is the last full year; 2026 comparisons cover part of a year.

**Heat: eight metros, 1980 to 2025**

- Delhi averaged 34.2 days a year at or above 40 °C, but the count swings from 63 (2010) to 10 (2020).
- Mean days a year at or above 35 °C: Ahmedabad 116.1 (most), Delhi 94.8, Chennai 82.7, Bengaluru 5.9 (fewest). Mumbai and Bengaluru never reach 40 °C in any year.
- Which city is hottest depends on the season. Pre-monsoon, Nagpur leads at 38.8 °C (Ahmedabad 37.8 °C). In the other three seasons the leader's margin is at most 0.3 °C, which the story treats as near ties.
- Under the pre-set rule, of 16 city-and-threshold series, 14 are testable: **0 rises, 1 fall (Delhi at 40 °C: −3.3 days per decade, interval −5.7 to −0.7) and 13 no clear change**. Two series are too rare to test (Mumbai and Bengaluru at 40 °C).
- Mann–Kendall flags 5 series at p < 0.05, and none of them is upward.
- Caveat: this is a reanalysis on a grid of about 9 km, one point per city, with no station records and no humidity. The result is "this data shows no rise", not "heat is not a problem".

**Air: PM2.5 at five U.S. mission monitors, January 2016 to August 2026**

- Delhi's monthly mean peaks in winter (November 216, December 201, January 198 µg/m³ on average) and bottoms out in August (29 µg/m³). Winter is **6.1x** the monsoon average.
- Delhi's monthly mean was above India's 24-hour standard (60 µg/m³) in 77 of 125 months (62%), and at or below the WHO 24-hour guideline (15 µg/m³) in 0.
- In the 97 months where all five monitors have a mean, Delhi is highest in 79. Kolkata is highest in 15, 10 of them in January or February. A typical December: Delhi 200, Kolkata 167, Mumbai 91, Hyderabad 80, Chennai 53 µg/m³.
- Delhi's calendar-year mean fell 22% from 118 µg/m³ (2016) to 92 µg/m³ (2025), the lowest being 89 in 2020. The 10 complete winters range from 183 to 233 µg/m³ with no steady direction (first 209, latest 200).
- Caveats: one monitor per city, AirNow data is preliminary, coverage is 83% to 98% of months by city, and 8 full years and 10 winters cannot separate policy from weather.

### 5b. Engineering results

Registered in `BUDGETS.md` before the chart engine was written and never raised afterwards. Measured on 2026-10-20 (Windows 11, Node 24, Chrome for Testing from puppeteer 25.9.0).

| Metric | Budget | Measured | Notes |
|---|---|---|---|
| Lighthouse, 4 pages × 4 categories | ≥ 95 each | 100 / 100 / 100 / 100 on `index`, `heat`, `air`; 99 / 100 / 100 / 100 on `grid` | Lighthouse 12.6.1, mobile form factor with simulated throttling, median of 3 runs per page |
| JavaScript shipped | ≤ 20 kB gzip (≤ 40 KB raw) | 15,941 B gzip; 38,110 B raw | Raw guard has 1.9 KB left |
| Layout shift (CLS) | < 0.02 over a full scroll | 0 on all four pages at 1350 px and 375 px | An injected 200 px shift reads 0.239, so the measurement is live |
| Story data | ≤ 150 KB per file | grid 16,281 B; heat 51,980 B; air 41,372 B | The build refuses to write a larger file |
| Prose numbers | 100% bound to facts | Every prose number matches the data | `uv run storydata check`; also a pytest |
| Narrow screens | No horizontal scroll at 375 px; chart and active step both visible | Passes on all three stories | Also covers keyboard steps and reduced motion; a run with reduced motion off fails it |
| Tests | — | 96 `pytest` tests, 51 `node --test` tests, all passing | Runtime dependencies in the site: 0 |

## 6. How to run

Tests and the site do not need the raw downloads, because `public/data/*.json` is committed.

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

`fetch` and `build` take an optional story name and run all three when none is given. A rebuild from the same raw files gives byte-identical JSON. A rebuild after the sources refresh can change facts, and `check` then fails until the affected prose is updated.

## 7. What I'd change at 100× scale

- **Refresh on a schedule, with alarms.** Today `fetch` is manual. At scale I would run it on a schedule, compare each file's SHA-256 with the recorded one, and on a change rebuild and run `check` automatically. A changed fact makes the prose check fail loudly, so the alert is "a human should re-read step 3", not a silent wrong sentence.
- **Template the prose.** The sentences are hand-written around fixed facts. If a refresh flips a conclusion (coal rising to falling), the words need to adapt too. I would move steps to templates with conditional wording and keep the same check.
- **Canvas past about 10,000 points.** SVG is right for 46 to 128 points per series. A daily series, or many series, needs Canvas or a downsampling step in the pipeline.
- **Station data for heat.** The honest next step for the heat story is India Meteorological Department station records for the same cities, plus a humidity-based measure (wet-bulb temperature), then a comparison against the reanalysis.
- **More monitors per city for air.** One monitor per city is the story's largest limit. Several monitors, validated rather than preliminary data, and a documented averaging rule would turn a monitor's line into a city's.
- **Fixed y-domains.** The story modules set fixed y-domains per step. They will need to be computed from the data (or checked against it) once data refreshes.

---

## References

- Ember, *Monthly Electricity Data*, CC BY 4.0: https://ember-energy.org/data/monthly-electricity-data/
- Open-Meteo, *Historical Weather API*, CC BY 4.0: https://open-meteo.com/en/docs/historical-weather-api
- Muñoz Sabater, J. (2019), *ERA5-Land hourly data from 1950 to present*, Copernicus Climate Change Service (C3S) Climate Data Store, doi:10.24381/cds.e2161bac. Generated using Copernicus Climate Change Service information.
- U.S. Department of State and U.S. EPA, *AirNow embassy archive*: https://files.airnowtech.org/airnow/EmbassyHistorical/
- WHO global air quality guidelines 2021 (PM2.5: 5 µg/m³ annual, 15 µg/m³ 24-hour).
- India National Ambient Air Quality Standards, 2009, Central Pollution Control Board (PM2.5: 40 µg/m³ annual, 60 µg/m³ 24-hour).
- Sen, P. K. (1968), "Estimates of the regression coefficient based on Kendall's tau", *Journal of the American Statistical Association* 63; Kendall, M. G. (1975), *Rank Correlation Methods* (Mann–Kendall trend test).
- Scrollytelling pattern: the IntersectionObserver "step" approach popularised by Russell Goldenberg's Scrollama. Consulted for the pattern only; no code from it is used.
