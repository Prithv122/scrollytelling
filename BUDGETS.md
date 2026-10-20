# Budgets

Registered on 2026-10-20, before the chart engine was committed. These are the pass/fail criteria
for the project. They are not raised after a measurement; a miss is reported here with the exact
number and its cause.

| Budget | Limit | How it is measured | Measured (2026-10-20) | Pass? |
|---|---|---|---|---|
| Lighthouse, every page (`index`, `grid`, `heat`, `air`) | ≥ 95 in Performance, Accessibility, Best Practices, SEO | `npm run lhci`: Lighthouse 12.6.1, its default mobile form factor with simulated throttling, 3 runs per page, median | 100 / 100 / 100 / 100 on `index`, `heat`, `air`; 99 / 100 / 100 / 100 on `grid` | ✅ |
| JavaScript shipped | ≤ 20 kB gzip total for `public/js/**` (and ≤ 40 KB unminified) | `tests/test_site.py` (gzip level 9 per file, summed) | 15,941 B gzip; 38,110 B unminified | ✅ (raw guard has 1.9 KB left) |
| Layout shift | CLS < 0.02, summed over a full scroll through every step | `npm run cls` (headless Chrome, `layout-shift` entries without recent input, desktop 1350 px and phone 375 px); a deliberately injected 200 px shift reads 0.239, so the measurement is live | 0 on all four pages at both widths | ✅ |
| Story data | ≤ 150 KB per `public/data/*.json` | `storydata build` refuses to write a larger file; `tests/test_site.py` | grid 16,281 B · heat 51,980 B · air 41,372 B | ✅ |
| Prose numbers | 100% bound to generated facts | `uv run storydata check` (also a pytest) | every prose number matches the data | ✅ |
| Narrow screens | no horizontal scroll at 375 px; chart and active step both visible | `npm run acceptance` (also keyboard steps and reduced motion); a run with reduced motion switched off fails it, so the check discriminates | passes on all three stories | ✅ |

Measured on commit `ddc784a` plus the chapter navigation change, Windows 11, Node 24, Chrome for
Testing from puppeteer 25.9.0. The registration said "desktop preset" for Lighthouse; the run
used Lighthouse's default mobile preset, which is the stricter of the two. The wording was
corrected, not the limit.
