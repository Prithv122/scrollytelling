# Resume Bullets — scrollytelling

Form: **action → technical specifics → measured outcome.**

---

## Bullets

- Built three scroll-driven data stories on India's power grid, heat and air quality with a hand-written SVG chart engine (16,727 B gzip JS, no chart library, 20 kB budget), scoring 100 in all four Lighthouse categories on every page with a layout shift of 0 across every scroll step.
- Wrote a Python pipeline that reduces 121 MB of open data (Ember, ERA5-Land, AirNow) to three JSON files of 16–61 KB with each source's licence and SHA-256 recorded, plus a CI check that fails when any number a reader sees (years and number words included) differs from the data, backed by 162 pytest and 54 Node tests.
- Tested 1980–2025 hot-day trends in 8 Indian cities (12 testable series) with Theil–Sen slopes and a moving-block bootstrap interval, finding no clear rise under either interval method and a fall in 1 series (4 under an independent-years interval), and reported the multiple-testing risk (about 0.6 false flags expected) and that the rule was not pre-registered.
- Acted on an independent review of the first version: replaced monthly-mean-versus-daily-limit comparisons with daily counts (Delhi above India's 24-hour standard on 57% of 3,735 days), rewrote overclaims, closed holes in the number check and added hash guards, then expanded the tests from 96 to 159.

## One-line variants by role

- **Data Analyst:** Turned 121 MB of open energy, weather and air-quality data into three checked scrollytelling reports (solar up 4.3x while coal rose 28.6%; Delhi winter PM2.5 6.1x the monsoon level, above India's 24-hour limit on 57% of counted days), with every figure in the text verified against the data by an automated test.
- **Data Scientist:** Tested hot-day trends in 8 cities (1980–2025) with Theil–Sen slopes, moving-block bootstrap intervals and a rank-based second view, finding no clear rise and a fall in 1 to 4 of 12 series depending on the interval, and stating the reanalysis-versus-station limits and the multiple-testing risk in the result.
- **AI / Software Engineer:** Built a dependency-free SVG chart engine and scroll-story framework (16,727 B gzip, Lighthouse 100 in all four categories, CLS 0) with a Python data pipeline, 162 pytest and 54 Node tests, and a CI check that fails when prose numbers drift from the data; deploy runs only after CI passes.

## Which roles this supports

- [ ] Data Scientist / ML
- [ ] AI Engineer (LLM/NLP/CV)
- [ ] Data Engineer
- [x] Data Analyst / Python Developer

The project is primarily a Data Analyst / Python Developer artefact, with a Software Engineer angle (front end, tests, CI) and a statistics angle (trend tests).

## Keywords this project earns

Vanilla JavaScript (ES modules), SVG, IntersectionObserver, accessibility (aria, live region, reduced motion, keyboard), Lighthouse, Core Web Vitals (CLS), Python 3.13, uv, polars, httpx, pytest, ruff, `node --test`, GitHub Actions, data licensing and provenance (SHA-256), Theil–Sen, Mann–Kendall, moving-block bootstrap, multiple-testing awareness, ERA5-Land reanalysis.
