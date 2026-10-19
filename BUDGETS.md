# Budgets

Registered on 2026-10-20, before the chart engine was committed. These are the pass/fail criteria
for the project. They are not raised after a measurement; a miss is reported here with the exact
number and its cause.

| Budget | Limit | How it is measured | Measured | Pass? |
|---|---|---|---|---|
| Lighthouse, every page (`index`, `grid`, `heat`, `air`) | ≥ 95 in Performance, Accessibility, Best Practices, SEO | `npm run lhci` (3 runs per page, median, desktop preset of Lighthouse CI) | _not yet_ | |
| JavaScript shipped | ≤ 20 kB gzip total for `public/js/**` (and ≤ 40 KB unminified) | `tests/test_site.py` (gzip level 9 per file, summed) | _not yet_ | |
| Layout shift | CLS < 0.02, summed over a full scroll through every step | `scripts/measure-cls.mjs` (headless Chrome, `layout-shift` entries without recent input) | _not yet_ | |
| Story data | ≤ 150 KB per `public/data/*.json` | `storydata build` refuses to write a larger file; `tests/test_site.py` | _not yet_ | |
| Prose numbers | 100% bound to generated facts | `uv run storydata check` (also a pytest) | _not yet_ | |
| Narrow screens | no horizontal scroll at 375 px; chart and active step both visible | browser check at 375 × 812 | _not yet_ | |
