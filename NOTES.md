# Build Notes — scrollytelling

Engineering log, 2026-10-20. What was decided, what broke, what was tried, and why one option won over another. The last section records an independent review of the first version and what it changed; where an earlier entry was superseded by it, the entry says so.

## Scope

- **Three chapters replaced the single-story brief.** The brief approved on 2026-09-30 was one weather story. On 2026-10-20 I replaced it with three India stories (grid, air, heat). Kept from the old brief: no chart library, no build step, prose numbers generated from data and tested, the budgets, and a caveat step where the data cannot support a claim. Changed: a Python pipeline reduces the sources to JSON, instead of the browser parsing CSV. Ember alone is 70 MB.
- **UPI dropped after a licence check.** I wanted a UPI-versus-cash story. No openly licensed, keyless source exists: NPCI is behind a bot wall, the RBI site is "All Rights Reserved", and data.gov.in has annual figures only. Rather than scrape something with unclear terms, I replaced the chapter with `heat` (ERA5-Land via Open-Meteo, CC BY 4.0).
- **Air source: AirNow over OpenAQ.** OpenAQ would have meant roughly 365 daily files per city-year. AirNow's embassy archive is one keyless file per city-year and is a U.S. Government work (public domain). The price is one monitor per city, and the story says so.

## What broke

- **A broken `common.py` edit, repaired within minutes.** A scripted edit meant to pass `newline="\n"` to the story and source writers left the argument malformed, and it was committed before I ran the tests. The next commit (`62f8aab`) repaired it. Lesson: run the tests before committing a mechanical edit.
- **Windows line endings would have made the JSON differ by OS.** Python's text mode writes `\r\n` on Windows, so the same build would give different bytes on Windows and on CI. Fix: write with `newline="\n"`, add `.gitattributes` (`* text=auto eol=lf`, `*.json text eol=lf`), and add a determinism test that builds twice and compares bytes.
- **`npm test` with a directory argument fails on Node 24.** `node --test test-js` is treated as a file path there. The script now uses a glob: `node --test "test-js/*.test.js"`.
- **argparse rejects a list default against `choices` on Python 3.13.** `nargs="*"` with `default=list(STORIES)` and `choices=STORIES` raised an error. Fix: no default on the parser; after parsing, an empty list is replaced with all stories (`ec27d84`).
- **Mobile cards covered the sticky chart.** On a phone the step cards scrolled over the chart they were describing. Fix: the chart is opaque and sits on top, the steps are sized to the space below it, and the activation line moves from 0.5 to 0.8 of the viewport on narrow screens. The 375 px acceptance check now asserts that the chart and the active step are both visible.
- **Heading and text rendered as separate cards.** The step heading and its paragraph were styled as two boxes. Fix: one `.step__card` wrapper per step (`ddc784a`).
- **Rule labels were drawn under the data lines.** A guideline label such as the 60 µg/m³ line was hidden behind the series. Fix: rules and their labels moved to the top layer of the SVG.
- **A hidden browser pane pauses `requestAnimationFrame`.** Tweens never finished there, so a screenshot showed the previous step. Visual checks use headless Chrome, which keeps frames running.

## Measurement hygiene

- **Lighthouse reports stayed local.** The Lighthouse config I copied from sibling repos used the "temporary public storage" upload target, which would have published reports for this repo. I changed it to `filesystem` (`.lighthouseci/reports`) before the first upload. Lighthouse also runs in its default mobile mode, which is stricter than the desktop preset the budget text originally named; the wording in `BUDGETS.md` was corrected, not the limit.
- **Negative controls for the checks.** A check that cannot fail proves nothing:
  - CLS: an injected 200 px shift reads 0.239, so the measurement is live; the real pages read 0.
  - Reduced motion: a run with reduced motion switched off fails the acceptance check, so the check discriminates.
- **Budgets were registered first.** `BUDGETS.md` was committed before the chart engine. Numbers measured on commit `2102e17`, before the review fixes below: Lighthouse 99 to 100 everywhere, JS 15,941 B gzip (38,110 B raw), CLS 0, data files 16,281 / 51,980 / 41,372 B. The review fixes changed the engine and the data files (JS is now 16,727 B gzip and 39,888 B raw against the 40,000 B raw guard; data files 16,474 / 61,234 / 47,135 B), so every browser measurement was re-run after them: Lighthouse 100 in all four categories on all four pages, CLS 0 at both widths, acceptance passing (commit `45d208c`, recorded in `BUDGETS.md`).
- **Per-file size guard on `heat.js` raised from 4,200 to 4,500 B.** That guard was never a registered budget: it was a working limit so each story module left room for the others under the registered site totals. Splitting heat's long method step into two steps (no change to the analysis) took the file to 4,408 B. The registered budgets were not changed and are tested separately: all of `public/js` at 39,888 B raw against 40,000 B, and 16,727 B gzip against 20,000 B. They measure different things, so each is checked on its own.

## Data decisions

- **Air cleaning rules** (in `src/storydata/stories/air.py`):
  - An hour is kept only if the provider's QC flag is `Valid`.
  - The -999 missing sentinel and negative values are dropped.
  - Values above 1,000 µg/m³ are dropped as implausible.
  - Repeated hour stamps (clock-change artefacts) keep the first reading.
  - A city-month gets a mean only if at least 50% of its hours are valid; otherwise it is `null` and the line breaks. Rows passing the rules in the months shown: 97%.
  - A day is counted against the 24-hour limits only if at least 18 of its 24 hours are valid. A day is above a standard if its mean is strictly higher, and within the WHO guideline if it is at or below it.
  - Mumbai's July 2018 reads oddly, and I could not check it against a second source. I kept it and say so in the air page footer rather than silently drop or smooth it.
- **Heat decision rule: chosen when the analysis was written, kept after the results came in.** A rise or fall only if the 95% interval of the Theil–Sen slope lies wholly on one side of zero. Interval: moving-block bootstrap over years (blocks of 5, 2,000 resamples, fixed seed). Mann–Kendall p-values are reported, but they do not decide. An earlier version of these notes and of the page said the rule was "fixed before results"; nothing independent (a dated commit before the data was fetched) shows that, so the claim was removed and a test fails if a page claims it again.
- **Heat sensitivity: a second interval, added after the results.** Sen's rank-based interval (tie-corrected variance of the Kendall statistic, z = 1.96) treats years as independent. It is narrower: 0 rises, 4 falls (Chennai ≥35 °C, Nagpur ≥35 °C, Delhi ≥40 °C, Hyderabad ≥40 °C) and 8 no clear change, against 1 fall (Delhi ≥40 °C) and 11 no clear change under the block interval. The rule stays the block interval; the second one is shown to say how much the method matters. It matters for falls (1 to 4) and not for rises (0 under both). I had justified the block bootstrap by autocorrelation in the yearly counts; measuring it afterwards gave a lag-1 autocorrelation of the detrended counts between −0.19 and +0.23, which is small. So the block interval is described as the cautious choice, not as demanded by the data.
- **Two near-misses stay "no clear change".** Chennai at 35 °C (interval −10.0 to 0.0) and Hyderabad at 40 °C (−2.9 to 0.0) end exactly at zero from below. Under the rule they are "no clear change", and the story says they lean down. Both are falls under the independent-years interval. Changing the rule to fit the results would defeat its purpose, so the stated rule stays.
- **Seasonal leaders are near ties.** Outside the pre-monsoon the first-to-second gap is at most 0.3 °C, so the story tells the reader to treat those three as near ties and makes one clear call (pre-monsoon, Nagpur).
- **Facts carry their own display text.** `display` is produced once, in the pipeline, by the formatters in `common.py`. The page must equal it. That removes the need for any formatting logic in the browser and makes the check a string comparison.

## Known gaps and things to revisit

- **Air y-domain.** Grid and heat compute their y-domains from the data, and tests check that every step's domain covers its data with headroom. The air story still uses a fixed domain (0 to 320 µg/m³, against a peak of 285), guarded by a test, and should compute it once data refreshes.
- **No hosted CI run yet.** The workflow files exist, but the checks in this log were run locally (hosted CI was unavailable). CI uses Node 22; the browser measurements were taken on Node 24.
- **Not deployed.** The Pages workflow is included but unused. It now runs only after the CI workflow has passed on `main` (see the review section).
- **Station data and humidity for heat; more monitors for air.** See "What I'd change at 100× scale" in the README.

## Independent review, 2026-10-20

An independent review of the first version found overclaims in the prose, holes in the number check, and a few engineering faults. Each finding and its fix, in the order of the commits that made them.

### Findings in the stories

| Story | What the review found | What I changed |
|---|---|---|
| Heat | "No rise" is stronger than a test with wide intervals supports. | Wording is now "no clear rise", and the page says "no clear change" is absence of evidence, not evidence of no change. |
| Heat | "14 testable series" came from a rule that skipped a series only if it averaged under one hot day a year. Kolkata and Chennai at 40 °C (1.3 and 1.4 days a year) passed it although most of their years have no hot day, so their intervals rested on a handful of years. | A series is tested only if at least 50% of its years have a hot day. 12 series are testable, 4 are too sparse (Mumbai, Kolkata, Chennai, Bengaluru at 40 °C). |
| Heat | The result depended on the interval method and the page did not say so. | Added Sen's rank-based interval as a second view. Falls: 1 (block bootstrap) versus 4 (independent years); rises: 0 under both; only Delhi ≥40 °C is a fall under both. Mann–Kendall flags 5 series, none upward. |
| Heat | The block bootstrap was justified by autocorrelation that had not been measured. | Measured it: lag-1 autocorrelation of the detrended counts is −0.19 to +0.23, small. The block interval is now described as the cautious choice. |
| Heat | "Rule fixed before results" could not be shown. | Reworded to "chosen when the analysis was written and kept after the results came in; not independently pre-registered", with a test that fails if a page claims a rule fixed in advance. |
| Heat | Delhi's fall was presented without the multiple-testing context. | The page states that with 12 tests about 0.6 false flags are expected and the chance of at least one is 46%. The heat page has 10 steps now. |
| Air | 77 of 125 months "above India's limit" compared monthly means with a 24-hour standard. | Counted by day: a day counts with at least 18 of 24 valid hours. Delhi has 3,735 counted days; 2,132 (57%) above 60 µg/m³; 63 (1.7%) at or below the WHO's 15 µg/m³. The earlier "never meets the WHO guideline" was wrong. The monthly chart's limit lines are marked as for scale only. |
| Air | "Delhi's yearly mean fell 22%" compared the latest year with the single highest year. | 2016 is the highest year; 2019 and 2022 are missing months and left out; from 2017 the yearly means stay between 89 and 107 µg/m³ with no clear direction. The Theil–Sen line over 8 years (−1.9 µg/m³ a year) is shown with the note that it does not establish a trend. The 22% is stated as a comparison with one year only. |
| Air | "Fine dust" is not what PM2.5 is called. | "Fine particles". |
| Grid | The heading "Coal did not fall. It kept rising." was false: coal fell in 2020 and 2025. | "Coal rose 28.6% over the period, with dips in 2020 and 2025" (a bound fact, `coal_dip_years`). |
| Grid | Added solar, coal and total TWh and their shares were computed from unrounded data, so the printed numbers did not add up. | Computed from the whole-TWh numbers shown: solar +158, coal +285, total +489; shares of growth 32.3% and 58.3%. |
| Grid | "Clean" included other renewables but the label listed only some sources. | Series label "Clean (non-fossil)", and the page defines it. |
| Grid | The recorded source URL was the dataset web page, not the file that was downloaded and hashed. | The source record now holds the CSV URL; the dataset page is still linked in the footer. |

### Findings in the checks and the engineering

| Area | What the review found | What I changed |
|---|---|---|
| `check.py` | It scanned only text inside `.step` elements. Header, `<noscript>`, footer and attributes were unchecked; years were exempt; number words ("five", "twice") passed. | It now scans the whole body, treats years as facts, flags number words and digits such as superscripts, and covers `aria-label`, `title` and `alt`. `data-ref` (and `<code>`) are allowed only for citations and identifiers. `<title>` and the meta description may hold years only. Method constants (thresholds, block size, resamples) became facts too. Direction words are covered by per-story claims tests that read the committed JSON (159 pytest tests now). |
| Hash guard | Grid and heat `build` did not compare the raw files with the SHA-256 recorded at fetch time, so an edited or partial download would have built silently. | `build` refuses a raw file whose hash differs (tests for both). |
| Retrieved date | Re-running `fetch` restamped every file with today's date even when the bytes were unchanged, so the recorded date said when the command ran, not when the data was first retrieved. | Air keeps a file's recorded date when its hash is unchanged. The "retrieved" date in each footer is a bound fact read from the source record. |
| Label overflow | Line-end labels could be pushed off the chart when many series were close together. | `nudgeLabels` shrinks its gap when the labels cannot fit; a thin leader line joins a moved label to its point. |
| Axis flash | When a step changed the y-axis format or unit, the tween mixed two scales for a few frames (tick labels could briefly show values from both). | The model carries an axis key; a new format or label snaps the axis and fades the series in. |
| Accessibility | The `aria-live` attribute sat on the whole chart container (the SVG and the data table), so a change anywhere inside it could be announced, not just the step description. | A hidden polite live region inside the chart carries only the per-step description. |
| Y-domains | Fixed per-step y-domains could clip data after a refresh, and nothing checked them. | Grid and heat compute their domains from the data; every story has a test that each step's domain covers its data with headroom. |
| Deploy before CI | The Pages workflow ran on every push to `main`, in parallel with CI, so a failing commit could be published. | The deploy workflow now runs on completion of the CI workflow and only when it succeeded, on the commit CI tested. The web job no longer downloads a browser it never starts. |

### What the fixes did to the numbers

- Tests: 159 `pytest` and 54 `node --test`, all passing (96 and 51 before the review).
- Story data: grid 16,474 B, heat 61,234 B, air 47,135 B, all under the 150 KB limit.
- JavaScript: 16,727 B gzip and 39,888 B raw. The raw guard is 40,000 B, so 112 B are left; the next engine change will need either trimming or an argued change to the guard, not a silent raise.

### What I would do differently

- Write the heat decision rule in a dated commit before fetching the data, so "fixed in advance" can be shown, not asserted.
- Write the claims tests (direction words, counts, "never") when the first draft of a page is written, instead of after a review finds the overclaims.
