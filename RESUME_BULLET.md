# Resume Bullets — scrollytelling

Form: **action → technical specifics → measured outcome.**

---

## Bullets

- Built three scroll-driven data stories on India's power grid, heat and air quality with a hand-written SVG chart engine (15,941 B gzip JS, no chart library), scoring 99–100 in all four Lighthouse categories with a layout shift of 0 across every scroll step.
- Wrote a Python pipeline that reduces 121 MB of open data (Ember, ERA5-Land, AirNow) to three JSON files of 16–52 KB with each source's licence and SHA-256 recorded, plus a CI check that fails when any number in the stories' text differs from the data.
- Tested 1980–2025 hot-day trends in 8 Indian cities with a decision rule fixed before the results (Theil–Sen slope, moving-block bootstrap), finding 0 rises, 1 fall and 13 no clear change in 14 testable series, backed by 96 pytest and 51 Node tests.

## One-line variants by role

- **Data Analyst:** Turned 121 MB of open energy, weather and air-quality data into three checked scrollytelling reports (solar up 4.3x while coal rose 28.6%; Delhi winter PM2.5 6.1x the monsoon level), with every figure in the text verified against the data by an automated test.
- **Data Scientist:** Tested hot-day trends in 8 cities (1980–2025) with Theil–Sen slopes and moving-block bootstrap intervals under a rule fixed in advance, finding 0 rises, 1 fall and 13 no clear change, and stating the reanalysis-versus-station limits in the result.
- **AI / Software Engineer:** Built a dependency-free SVG chart engine and scroll-story framework (15,941 B gzip, CLS 0, Lighthouse 99–100) with a Python data pipeline, 96 pytest and 51 Node tests, and a CI check that fails when prose numbers drift from the data.

## Which roles this supports

- [ ] Data Scientist / ML
- [ ] AI Engineer (LLM/NLP/CV)
- [ ] Data Engineer
- [x] Data Analyst / Python Developer

The project is primarily a Data Analyst / Python Developer artefact, with a Software Engineer angle (front end, tests, CI) and a statistics angle (trend tests).

## Keywords this project earns

Vanilla JavaScript (ES modules), SVG, IntersectionObserver, accessibility (aria, reduced motion, keyboard), Lighthouse, Core Web Vitals (CLS), Python 3.13, uv, polars, httpx, pytest, ruff, `node --test`, GitHub Actions, data licensing and provenance (SHA-256), Theil–Sen, Mann–Kendall, moving-block bootstrap, ERA5-Land reanalysis.
