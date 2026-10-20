# Build Notes — scrollytelling

Engineering log, 2026-10-20. What was decided, what broke, what was tried, and why one option won over another.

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
- **Budgets were registered first.** `BUDGETS.md` was committed before the chart engine. Final numbers: Lighthouse 99 to 100 everywhere, JS 15,941 B gzip (38,110 B raw, 1.9 KB left under the raw guard), CLS 0, data files 16,281 / 51,980 / 41,372 B.

## Data decisions

- **Air cleaning rules** (in `src/storydata/stories/air.py`):
  - An hour is kept only if the provider's QC flag is `Valid`.
  - The -999 missing sentinel and negative values are dropped.
  - Values above 1,000 µg/m³ are dropped as implausible.
  - Repeated hour stamps (clock-change artefacts) keep the first reading.
  - A city-month gets a mean only if at least 50% of its hours are valid; otherwise it is `null` and the line breaks. Rows passing the rules in the months shown: 97%.
  - Mumbai's July 2018 reads oddly, and I could not check it against a second source. I kept it and say so in the air page footer rather than silently drop or smooth it.
- **Heat trend rule fixed before results.** The decision rule is written in the code before any result was seen: a rise or fall only if the 95% interval of the Theil–Sen slope lies wholly on one side of zero. Interval: moving-block bootstrap over years (blocks of 5, 2,000 resamples, fixed seed). Mann–Kendall p-values are reported, but they do not decide.
- **Heat sensitivity.** A textbook interval that treats years as independent is narrower and would call more series falls; I did not keep that comparison as a test, so the repo makes no count claim for it. I kept the block bootstrap because yearly counts are autocorrelated, and the footer says the textbook interval would call more falls.
- **Two near-misses stay "no clear change".** Chennai at 35 °C (interval −10.0 to 0.0) and Hyderabad at 40 °C (−2.9 to 0.0) end exactly at zero. Under the rule they are "no clear change", and the story says they lean down. Moving the rule after seeing them would defeat the point of fixing it first.
- **Seasonal leaders are near ties.** Outside the pre-monsoon the first-to-second gap is at most 0.3 °C, so the story tells the reader to treat those three as near ties and makes one clear call (pre-monsoon, Nagpur).
- **Facts carry their own display text.** `display` is produced once, in the pipeline, by the formatters in `common.py`. The page must equal it. That removes the need for any formatting logic in the browser and makes the check a string comparison.

## Known gaps and things to revisit

- **Fixed y-domains.** The story modules set fixed y-domains per step (for example `[0, 220]` days for the heat step at 35 °C). They fit today's data. After a data refresh they may clip or waste space, and nothing checks them.
- **No hosted CI run yet.** The workflow files exist, but the checks in this log were run locally. CI uses Node 22; the measurements above were taken on Node 24.
- **Not deployed.** The Pages workflow is included but unused.
- **Station data and humidity for heat; more monitors for air.** See "What I'd change at 100× scale" in the README.
