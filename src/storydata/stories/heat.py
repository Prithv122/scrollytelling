"""``heat``: hot days in eight Indian cities, 1980-2025, from the ERA5-Land reanalysis.

Data: Open-Meteo Historical Weather API (``models=era5_land``), daily maximum 2 m temperature,
one request per city for the whole period, saved unmodified under ``data/raw/heat/``. ERA5-Land
is a modelled reanalysis on a grid of about 9 km, not a set of station readings.

Pure functions count hot days (``hot_days``), fit a Theil-Sen trend (``theil_sen``), bound it with
a moving-block bootstrap over years (``bootstrap_interval``, the stated rule) and, as a check on
how much the method matters, with Sen's rank-based interval that treats years as independent
(``sen_interval``), run a Mann-Kendall test (``mann_kendall``), measure the lag-1 autocorrelation
of the detrended counts (``lag1_autocorr``) and compare two fixed periods (``period_mean``).
``fetch`` and ``build`` are thin wrappers that touch the network and the disk; ``build`` refuses a
raw file whose SHA-256 differs from the one recorded when it was fetched.
"""

from __future__ import annotations

import calendar
import json
import math
import random
import time
from pathlib import Path
from statistics import NormalDist

import httpx

from storydata import common
from storydata.common import fact, fmt_num, fmt_pct

STORY_ID = "heat"

# --- the request: everything that defines the data, fixed ---------------------------------

API_URL = "https://archive-api.open-meteo.com/v1/archive"
MODEL = "era5_land"  # Open-Meteo's name for the ERA5-Land reanalysis
START_DATE = "1980-01-01"
END_DATE = "2025-12-31"
TIMEZONE = "Asia/Kolkata"
DAILY_VARIABLE = "temperature_2m_max"
DOCS_URL = "https://open-meteo.com/en/docs/historical-weather-api"
LICENCE = "CC BY 4.0"
LICENCE_URL = "https://open-meteo.com/en/licence"
TERMS_URL = "https://open-meteo.com/en/terms"
PAUSE_SECONDS = 4.0  # between requests; the free tier allows far more, we ask for little

# key -> (label, latitude, longitude). Each point is the city-centre coordinate, 4 decimals.
# Open-Meteo answers with the centre of the nearest ERA5-Land grid cell, recorded in the raw file.
CITIES: dict[str, tuple[str, float, float]] = {
    "delhi": ("Delhi", 28.6139, 77.2090),
    "mumbai": ("Mumbai", 19.0760, 72.8777),
    "kolkata": ("Kolkata", 22.5726, 88.3639),
    "chennai": ("Chennai", 13.0827, 80.2707),
    "bengaluru": ("Bengaluru", 12.9716, 77.5946),
    "hyderabad": ("Hyderabad", 17.3850, 78.4867),
    "ahmedabad": ("Ahmedabad", 23.0225, 72.5714),
    "nagpur": ("Nagpur", 21.1458, 79.0882),
}

# --- the analysis plan: chosen when the analysis was written, kept after the results came in.
# It was not independently pre-registered.

THRESHOLDS = (35, 40)  # degrees C; a hot day has a daily maximum >= the threshold (inclusive)
FIRST_YEAR, LAST_YEAR = 1980, 2025
MAX_MISSING_DAYS = 10  # a year with more missing days than this is null, not a short count
EARLY = (1980, 1999)  # the two fixed 20-year periods compared
LATE = (2006, 2025)
CONFIDENCE = 0.95
BOOTSTRAP_RESAMPLES = 2000
BLOCK_YEARS = 5  # moving-block length: the cautious choice, keeps neighbouring years together
SEED = 20261020
MIN_NONZERO_SHARE = 0.5  # a series needs a hot day in this share of its years, else too sparse
DECISION_RULE = (
    "A change is called a rise (or a fall) only if the 95% interval of the Theil-Sen slope lies "
    "entirely above (or below) zero. If it includes zero the call is no clear change. A series "
    "with a hot day in fewer than half of its years is too sparse to test."
)
SEASONS = {  # India Meteorological Department's four seasons, by calendar month
    "winter": ("Winter", (1, 2)),
    "pre_monsoon": ("Pre-monsoon", (3, 4, 5)),
    "monsoon": ("Monsoon", (6, 7, 8, 9)),
    "post_monsoon": ("Post-monsoon", (10, 11, 12)),
}
MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]  # fmt: skip

YEARS = list(range(FIRST_YEAR, LAST_YEAR + 1))


# --- fetch --------------------------------------------------------------------------------


def request_url(city: str) -> str:
    _, lat, lon = CITIES[city]
    return (
        f"{API_URL}?latitude={lat:.4f}&longitude={lon:.4f}"
        f"&start_date={START_DATE}&end_date={END_DATE}"
        f"&daily={DAILY_VARIABLE}&timezone={TIMEZONE.replace('/', '%2F')}&models={MODEL}"
    )


def raw_path(city: str) -> Path:
    return common.RAW_DIR / STORY_ID / f"{city}.json"


def fetch() -> list[common.Source]:
    sources = []
    for i, city in enumerate(CITIES):
        if i:
            time.sleep(PAUSE_SECONDS)
        dest = raw_path(city)
        for attempt in range(4):
            try:
                common.download(request_url(city), dest)
                break
            except httpx.HTTPStatusError as e:
                if e.response.status_code != 429 or attempt == 3:
                    raise
                time.sleep(65)  # asked to slow down; the minutely limit resets after a minute
        sources.append(
            common.make_source(
                name=f"Open-Meteo Historical Weather API, ERA5-Land, {CITIES[city][0]}",
                url=request_url(city),
                licence=LICENCE,
                licence_url=LICENCE_URL,
                path=dest,
            )
        )
    return sources


# --- reading the raw files ----------------------------------------------------------------


def read_daily(path: Path) -> tuple[list[str], list[float | None]]:
    """Dates and daily maxima from an Open-Meteo response (nulls kept as None)."""
    daily = json.loads(path.read_text(encoding="utf-8"))["daily"]
    times, values = daily["time"], daily[DAILY_VARIABLE]
    if len(times) != len(values):
        raise ValueError(f"{path.name}: time and value lists differ in length")
    return times, values


def read_cell(path: Path) -> tuple[float, float, float]:
    """Grid-cell centre (latitude, longitude) and elevation (m), as the service reports them."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc["latitude"], doc["longitude"], doc["elevation"]


def days_in_year(year: int) -> int:
    return 366 if (year % 4 == 0 and year % 100 != 0) or year % 400 == 0 else 365


# --- hot days -----------------------------------------------------------------------------


def hot_days(
    times: list[str],
    values: list[float | None],
    threshold: float,
    *,
    years: list[int] = YEARS,
    max_missing: int = MAX_MISSING_DAYS,
    months: tuple[int, ...] | None = None,
) -> list[int | None]:
    """Days per year with a maximum >= ``threshold`` (inclusive), aligned to ``years``.

    A null reading is skipped and counted as missing. A day absent from ``times`` is missing too.
    A year with more than ``max_missing`` missing days is None rather than a short count.
    ``months`` limits which calendar months are counted; the missing-day rule still looks at the
    whole year.
    """
    hot: dict[int, int] = {}
    seen: dict[int, int] = {}
    for t, v in zip(times, values, strict=True):
        if v is None:
            continue
        y = int(t[:4])
        seen[y] = seen.get(y, 0) + 1
        if v >= threshold and (months is None or int(t[5:7]) in months):
            hot[y] = hot.get(y, 0) + 1
    return [
        hot.get(y, 0) if days_in_year(y) - seen.get(y, 0) <= max_missing else None for y in years
    ]


def missing_days(times: list[str], values: list[float | None]) -> int:
    """Null readings plus days absent from the requested period."""
    expected = sum(days_in_year(y) for y in YEARS)
    return expected - sum(1 for v in values if v is not None)


def season_means(
    times: list[str], values: list[float | None], seasons: dict = SEASONS
) -> dict[str, float]:
    """Mean daily maximum over all years, per season (nulls skipped)."""
    month_to_season = {m: key for key, (_, months) in seasons.items() for m in months}
    total: dict[str, float] = dict.fromkeys(seasons, 0.0)
    n: dict[str, int] = dict.fromkeys(seasons, 0)
    for t, v in zip(times, values, strict=True):
        if v is None:
            continue
        key = month_to_season[int(t[5:7])]
        total[key] += v
        n[key] += 1
    return {k: total[k] / n[k] for k in seasons}


def year_means(
    times: list[str],
    values: list[float | None],
    months: tuple[int, ...],
    *,
    years: list[int] = YEARS,
    max_missing: int = MAX_MISSING_DAYS,
) -> list[float | None]:
    """Mean daily maximum over ``months`` of each year; None if too many days are missing."""
    total: dict[int, float] = {}
    seen: dict[int, int] = {}
    for t, v in zip(times, values, strict=True):
        if v is None or int(t[5:7]) not in months:
            continue
        y = int(t[:4])
        total[y] = total.get(y, 0.0) + v
        seen[y] = seen.get(y, 0) + 1
    out: list[float | None] = []
    for y in years:
        expected = sum(calendar.monthrange(y, m)[1] for m in months)
        n = seen.get(y, 0)
        out.append(total[y] / n if n and expected - n <= max_missing else None)
    return out


def month_profile(
    times: list[str], values: list[float | None], threshold: float, *, n_years: int = len(YEARS)
) -> list[float]:
    """Mean hot days per calendar month (index 0 = January), averaged over ``n_years``."""
    counts = [0] * 12
    for t, v in zip(times, values, strict=True):
        if v is not None and v >= threshold:
            counts[int(t[5:7]) - 1] += 1
    return [c / n_years for c in counts]


# --- trend and tests ----------------------------------------------------------------------


def _median(a: list[float]) -> float:
    s = sorted(a)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def theil_sen(xs: list[float], ys: list[float | None]) -> tuple[float, float] | None:
    """Theil-Sen line (slope, intercept): median of pairwise slopes, median of y - slope * x.

    Pairs with a null y, or with equal x, are skipped. None if fewer than two usable points.
    """
    pts = [(x, y) for x, y in zip(xs, ys, strict=True) if y is not None]
    slopes = [
        (pts[j][1] - pts[i][1]) / (pts[j][0] - pts[i][0])
        for i in range(len(pts))
        for j in range(i + 1, len(pts))
        if pts[j][0] != pts[i][0]
    ]
    if not slopes:
        return None
    slope = _median(slopes)
    return slope, _median([y - slope * x for x, y in pts])


def bootstrap_interval(
    xs: list[float],
    ys: list[float | None],
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    block: int = BLOCK_YEARS,
    seed: int = SEED,
    confidence: float = CONFIDENCE,
) -> tuple[float, float] | None:
    """Percentile interval of the Theil-Sen slope under a moving-block bootstrap over years.

    Each resample draws overlapping blocks of ``block`` consecutive (year, count) pairs with
    replacement until it has as many pairs as the data, so autocorrelation within a few years is
    kept. The generator is seeded: same inputs, same interval.
    """
    pts = [(x, y) for x, y in zip(xs, ys, strict=True) if y is not None]
    n = len(pts)
    if n < 2:
        return None
    if len({y for _, y in pts}) == 1:  # a flat series: every resample has slope zero
        return 0.0, 0.0
    block = min(block, n)
    rng = random.Random(seed)
    n_blocks = math.ceil(n / block)
    slopes: list[float] = []
    for _ in range(resamples):
        sample: list[tuple[float, float]] = []
        for _ in range(n_blocks):
            start = rng.randrange(n - block + 1)
            sample.extend(pts[start : start + block])
        fit = theil_sen([p[0] for p in sample[:n]], [p[1] for p in sample[:n]])
        if fit is not None:
            slopes.append(fit[0])
    if not slopes:
        return None
    slopes.sort()
    a = (1 - confidence) / 2
    m = len(slopes)
    lo, hi = slopes[math.floor(a * m)], slopes[min(m - 1, math.ceil((1 - a) * m) - 1)]
    return lo + 0.0, hi + 0.0  # + 0.0 turns -0.0 into 0.0


def mann_kendall(ys: list[float | None]) -> tuple[int, float]:
    """Mann-Kendall test on a series in time order: (S, two-sided p), normal approximation.

    Uses the tie-corrected variance and the continuity correction. All-tied input gives
    S = 0, p = 1.
    """
    v = [y for y in ys if y is not None]
    n = len(v)
    s = sum((v[j] > v[i]) - (v[j] < v[i]) for i in range(n) for j in range(i + 1, n))
    ties: dict[float, int] = {}
    for y in v:
        ties[y] = ties.get(y, 0) + 1
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in ties.values())) / 18
    if var <= 0 or s == 0:
        return s, 1.0
    z = (s - 1) / math.sqrt(var) if s > 0 else (s + 1) / math.sqrt(var)
    return s, math.erfc(abs(z) / math.sqrt(2))


def nonzero_share(counts: list[int | None]) -> float:
    """Share of the non-null years that have at least one hot day."""
    v = [c for c in counts if c is not None]
    return sum(1 for c in v if c > 0) / len(v) if v else 0.0


def lag1_autocorr(
    years: list[int], counts: list[float | None], fit: tuple[float, float] | None
) -> float | None:
    """Lag-1 autocorrelation of the detrended counts (residuals about the fitted line).

    Only pairs of consecutive calendar years with both values present are used for the
    cross-product; the mean and variance use every residual. None when there is no fit or the
    residuals do not vary.
    """
    if fit is None:
        return None
    slope, icpt = fit
    res = {y: c - (icpt + slope * y) for y, c in zip(years, counts, strict=True) if c is not None}
    if len(res) < 3:
        return None
    mean = sum(res.values()) / len(res)
    den = sum((e - mean) ** 2 for e in res.values())
    if den <= 1e-12:
        return None
    num = sum((res[y] - mean) * (res[y + 1] - mean) for y in res if y + 1 in res)
    return num / den


def sen_interval(
    xs: list[float], ys: list[float | None], *, confidence: float = CONFIDENCE
) -> tuple[float, float] | None:
    """Sen's rank-based interval for the Theil-Sen slope, which treats the years as independent.

    With N pairwise slopes sorted ascending and C = z * sqrt(Var(S)) (the tie-corrected Kendall
    variance, as in ``mann_kendall``), the interval runs from the slope at rank (N - C) / 2 to the
    slope at rank (N + C) / 2 + 1 (1-based, interpolated, clamped to the extremes).
    """
    pts = [(x, y) for x, y in zip(xs, ys, strict=True) if y is not None]
    n = len(pts)
    slopes = sorted(
        (pts[j][1] - pts[i][1]) / (pts[j][0] - pts[i][0])
        for i in range(n)
        for j in range(i + 1, n)
        if pts[j][0] != pts[i][0]
    )
    if not slopes:
        return None
    ties: dict[float, int] = {}
    for _, y in pts:
        ties[y] = ties.get(y, 0) + 1
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in ties.values())) / 18
    c = NormalDist().inv_cdf(0.5 + confidence / 2) * math.sqrt(max(var, 0.0))
    last = len(slopes) - 1

    def at(rank: float) -> float:
        pos = min(max(rank - 1, 0.0), float(last))
        lo = math.floor(pos)
        hi = min(lo + 1, last)
        return slopes[lo] + (slopes[hi] - slopes[lo]) * (pos - lo)

    n_slopes = len(slopes)
    return at((n_slopes - c) / 2) + 0.0, at((n_slopes + c) / 2 + 1) + 0.0


def period_mean(years: list[int], values: list[float | None], lo: int, hi: int) -> float | None:
    """Mean of the non-null values for years ``lo`` to ``hi`` inclusive."""
    v = [y for yr, y in zip(years, values, strict=True) if lo <= yr <= hi and y is not None]
    return sum(v) / len(v) if v else None


def verdict(share: float, interval: tuple[float, float] | None) -> str:
    """Apply DECISION_RULE: 'rise', 'fall', 'no clear change' or 'too sparse'.

    ``share`` is the share of years with at least one hot day (``nonzero_share``).
    """
    if interval is None or share < MIN_NONZERO_SHARE or interval == (0.0, 0.0):
        return "too sparse"
    lo, hi = interval
    if lo > 0:
        return "rise"
    if hi < 0:
        return "fall"
    return "no clear change"


def analyse(
    times: list[str],
    values: list[float | None],
    threshold: float,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict:
    """Everything the story says about one city and one threshold."""
    counts = hot_days(times, values, threshold)
    xs = [float(y) for y in YEARS]
    fit = theil_sen(xs, counts)
    interval = bootstrap_interval(xs, counts, resamples=resamples)
    valid = [c for c in counts if c is not None]
    mean_all = sum(valid) / len(valid) if valid else 0.0
    s, p = mann_kendall(counts)
    share = nonzero_share(counts)
    sen = sen_interval(xs, counts)
    return {
        "counts": counts,
        "fit": fit,
        "interval": interval,
        "sen": sen,
        "share": share,
        "autocorr": lag1_autocorr(YEARS, counts, fit),
        "mk_s": s,
        "mk_p": p,
        "mean_all": mean_all,
        "early": period_mean(YEARS, counts, *EARLY),
        "late": period_mean(YEARS, counts, *LATE),
        "verdict": verdict(share, interval),
        "sen_verdict": verdict(share, sen),
    }


# --- the story document ---------------------------------------------------------------------

MODEL_NAME = "ERA5-Land"
MINUS = chr(0x2212)  # a real minus sign, so negative numbers read cleanly in prose
EN_DASH = chr(0x2013)
MK_ALPHA = 0.05  # Mann-Kendall p below this is reported as "flagged"; the decision rule ignores it
GRID_KM = 9  # ERA5-Land native grid spacing as stated by ECMWF
LEAD, CONTRAST = "delhi", "mumbai"  # the two cities the seasonality step compares
APR_JUN, JUL_OCT = (4, 5, 6), (7, 8, 9, 10)


def fmt_signed(x: float, digits: int = 1) -> str:
    """'+3.1', '-0.4' with a real minus sign, '0.0' when it rounds to zero."""
    r = round(x, digits)
    if r == 0:
        return f"{0:.{digits}f}"
    return f"{'+' if r > 0 else MINUS}{abs(r):.{digits}f}"


def fmt_interval(lo: float, hi: float, digits: int = 1) -> str:
    return f"{fmt_signed(lo, digits)} to {fmt_signed(hi, digits)}"


def fmt_p(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def fmt_c(x: float) -> str:
    return f"{x:.1f} °C"


def join_names(names: list[str]) -> str:
    if not names:
        return "none"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def long_date(iso: str) -> str:
    y, m, d = (int(p) for p in iso.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


def _peak(profile: list[float]) -> int:
    return max(range(12), key=lambda i: (profile[i], -i))  # earliest month wins a tie


def _series(label: str, unit: str, values: list) -> dict:
    return {
        "label": label,
        "unit": unit,
        "values": [[str(y), v] for y, v in zip(YEARS, values, strict=True)],
    }


def compute_facts(
    data: dict[str, tuple[list[str], list[float | None]]],
    res: dict[str, dict[int, dict]],
    sources: list[dict],
    cells: dict[str, tuple[float, float, float]],
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, dict]:
    label = {c: CITIES[c][0] for c in CITIES}
    f: dict[str, dict] = {}
    for t in THRESHOLDS:
        f[f"thr_{t}"] = fact(t, f"{t} °C", f"hot-day threshold, daily maximum at or above {t}")
    f["model"] = fact(MODEL_NAME, MODEL_NAME, "name of the reanalysis")
    f["grid_km"] = fact(GRID_KM, f"{GRID_KM} km", "ERA5-Land native grid spacing, per ECMWF")
    f["confidence"] = fact(CONFIDENCE, fmt_pct(CONFIDENCE, 0), "level of the slope intervals")
    f["mk_alpha"] = fact(MK_ALPHA, f"{MK_ALPHA:.2f}", "Mann-Kendall p-value flag level")
    f["early_span"] = fact(
        f"{EARLY[0]}-{EARLY[1]}", f"{EARLY[0]}{EN_DASH}{EARLY[1]}", "early period"
    )
    f["late_span"] = fact(f"{LATE[0]}-{LATE[1]}", f"{LATE[0]}{EN_DASH}{LATE[1]}", "late period")
    f["n_cities"] = fact(len(CITIES), fmt_num(len(CITIES)), "cities in the data")
    f["first_year"] = fact(FIRST_YEAR, str(FIRST_YEAR), "first year of the data")
    f["last_year"] = fact(LAST_YEAR, str(LAST_YEAR), "last year of the data")
    f["n_years"] = fact(len(YEARS), fmt_num(len(YEARS)), "years in the data")
    f["start_date"] = fact(START_DATE, START_DATE, "first day requested")
    f["end_date"] = fact(END_DATE, END_DATE, "last day requested")
    f["max_missing"] = fact(
        MAX_MISSING_DAYS,
        fmt_num(MAX_MISSING_DAYS),
        "missing days a year allowed before it is blank",
    )
    f["resamples"] = fact(resamples, fmt_num(resamples), "bootstrap resamples per series")
    f["block_years"] = fact(BLOCK_YEARS, fmt_num(BLOCK_YEARS), "bootstrap block length, years")
    f["min_nonzero_share"] = fact(
        MIN_NONZERO_SHARE,
        fmt_pct(MIN_NONZERO_SHARE, 0),
        "share of years that need a hot day for a series to be tested",
    )
    z = NormalDist().inv_cdf(0.5 + CONFIDENCE / 2)
    f["sen_z"] = fact(round(z, 2), f"{z:.2f}", "normal quantile used for the rank-based interval")
    f["n_seasons"] = fact(len(SEASONS), fmt_num(len(SEASONS)), "seasons used")
    f["n_near_tie"] = fact(
        len(SEASONS) - 1, fmt_num(len(SEASONS) - 1), "seasons other than the pre-monsoon"
    )
    for c in CITIES:
        _, lat, lon = CITIES[c]
        clat, clon, elev = cells[c]
        f[f"{c}_point"] = fact(
            [lat, lon], f"{lat:.4f}, {lon:.4f}", f"{label[c]}: requested point, latitude, longitude"
        )
        f[f"{c}_cell"] = fact(
            [round(clat, 1), round(clon, 1)],
            f"{clat:.1f}, {clon:.1f}",
            f"{label[c]}: centre of the grid cell the service used",
        )
        f[f"{c}_elev"] = fact(elev, f"{elev:.0f} m", f"{label[c]}: elevation of that cell")
    gaps_total = sum(missing_days(*data[c]) for c in CITIES)
    f["missing_total"] = fact(gaps_total, fmt_num(gaps_total), "days missing, all cities together")
    f["retrieved"] = fact(
        max(s["retrieved"] for s in sources),
        long_date(max(s["retrieved"] for s in sources)),
        "date the raw files were downloaded",
    )

    # One block of facts per city and threshold: the footer table and the prose both use them.
    tested: list[tuple[str, int]] = []
    for c in CITIES:
        for t in THRESHOLDS:
            r = res[c][t]
            k = f"{c}_{t}"
            what = f"{label[c]}, days a year at or above {t} degrees C"
            f[f"{k}_mean"] = fact(
                round(r["mean_all"], 3),
                fmt_num(r["mean_all"], 1),
                f"{what}, mean {FIRST_YEAR}-{LAST_YEAR}",
            )
            for tag, span in (("early", EARLY), ("late", LATE)):
                m = r[tag]
                f[f"{k}_{tag}"] = fact(
                    None if m is None else round(m, 3),
                    "n/a" if m is None else fmt_num(m, 1),
                    f"{what}, mean {span[0]}-{span[1]}",
                )
            sparse = r["verdict"] == "too sparse"
            if sparse:
                slope = ci = p = sen = None
                s_disp = ci_disp = p_disp = sen_disp = "n/a"
                v_disp = sv_disp = "too sparse to test"
            else:
                tested.append((c, t))
                sen = [round(r["sen"][0] * 10, 3), round(r["sen"][1] * 10, 3)]
                sen_disp = fmt_interval(*(x * 10 for x in r["sen"]))
                sv_disp = r["sen_verdict"]
                slope = r["fit"][0] * 10
                lo, hi = r["interval"][0] * 10, r["interval"][1] * 10
                s_disp, ci_disp, p_disp = fmt_signed(slope), fmt_interval(lo, hi), fmt_p(r["mk_p"])
                ci = [round(lo, 3), round(hi, 3)]
                slope, p = round(slope, 3), round(r["mk_p"], 4)
                v_disp = r["verdict"]
            f[f"{k}_slope"] = fact(slope, s_disp, f"{what}, Theil-Sen slope, days per decade")
            f[f"{k}_ci"] = fact(
                ci, ci_disp, f"{what}, {fmt_pct(CONFIDENCE, 0)} interval of the slope"
            )
            f[f"{k}_p"] = fact(p, p_disp, f"{what}, Mann-Kendall two-sided p-value")
            f[f"{k}_verdict"] = fact(r["verdict"], v_disp, f"{what}, call under the decision rule")
            f[f"{k}_sen_ci"] = fact(
                sen, sen_disp, f"{what}, {fmt_pct(CONFIDENCE, 0)} rank-based interval, per decade"
            )
            f[f"{k}_sen_verdict"] = fact(
                r["sen_verdict"], sv_disp, f"{what}, call under the independent-years interval"
            )

    # Step 1: Delhi at 40.
    d40 = res[LEAD][40]["counts"]
    have = [i for i in range(len(YEARS)) if d40[i] is not None]
    hi_i = max(have, key=lambda i: (d40[i], -i))
    lo_i = min(have, key=lambda i: (d40[i], i))
    f[f"{LEAD}_40_max"] = fact(d40[hi_i], fmt_num(d40[hi_i]), "most days in one year")
    f[f"{LEAD}_40_max_year"] = fact(YEARS[hi_i], str(YEARS[hi_i]), "year with the most such days")
    f[f"{LEAD}_40_min"] = fact(d40[lo_i], fmt_num(d40[lo_i]), "fewest days in one year")
    f[f"{LEAD}_40_min_year"] = fact(YEARS[lo_i], str(YEARS[lo_i]), "year with the fewest such days")

    # Step 2: who reaches 40 at all.
    never = [label[c] for c in CITIES if max(n for n in res[c][40]["counts"] if n is not None) == 0]
    f["zero_40_cities"] = fact(never, join_names(never), "cities with no day at 40 in any year")

    # Step 3: the spread at 35.
    order = sorted(CITIES, key=lambda c: (-res[c][35]["mean_all"], list(CITIES).index(c)))
    top, bottom = order[0], order[-1]
    f["max_35_city"] = fact(label[top], label[top], "city with the most days at 35, on average")
    f["max_35_mean"] = fact(
        round(res[top][35]["mean_all"], 3),
        fmt_num(res[top][35]["mean_all"], 1),
        "its mean days a year",
    )
    f["min_35_city"] = fact(
        label[bottom], label[bottom], "city with the fewest days at 35, on average"
    )
    f["min_35_mean"] = fact(
        round(res[bottom][35]["mean_all"], 3),
        fmt_num(res[bottom][35]["mean_all"], 1),
        "its mean days a year",
    )

    # Step 4: when in the year.
    td, vd = data[LEAD]
    p40, p35 = month_profile(td, vd, 40), month_profile(td, vd, 35)
    for t, prof in ((40, p40), (35, p35)):
        pk = _peak(prof)
        f[f"{LEAD}_{t}_peak_month"] = fact(
            pk + 1, MONTHS[pk], f"{label[LEAD]}: month with the most days at {t}"
        )
        f[f"{LEAD}_{t}_peak_days"] = fact(
            round(prof[pk], 3), fmt_num(prof[pk], 1), "mean days in that month"
        )
    for key, months, what in (
        ("aprjun", APR_JUN, "April to June"),
        ("julyoct", JUL_OCT, "July to October"),
    ):
        share = sum(p35[m - 1] for m in months) / sum(p35)
        f[f"{LEAD}_35_{key}_share"] = fact(
            round(share, 4), fmt_pct(share, 0), f"share of {label[LEAD]}'s days at 35 in {what}"
        )
    pm = month_profile(*data[CONTRAST], 35)
    pk = _peak(pm)
    f[f"{CONTRAST}_35_peak_month"] = fact(
        pk + 1, MONTHS[pk], f"{label[CONTRAST]}: month with the most days at 35"
    )
    f[f"{CONTRAST}_35_peak_days"] = fact(
        round(pm[pk], 3), fmt_num(pm[pk], 1), "mean days in that month"
    )

    # Step 5: hottest city by season (mean daily maximum).
    means = {c: season_means(*data[c]) for c in CITIES}
    gaps = []
    for sk, (sname, _months) in SEASONS.items():
        sname = sname.lower()
        ranked = sorted(CITIES, key=lambda c: (-means[c][sk], list(CITIES).index(c)))
        first, second = ranked[0], ranked[1]
        for tag, c in (("first", first), ("second", second)):
            f[f"{sk}_{tag}"] = fact(
                label[c], label[c], f"{sname}: {tag} place by mean daily maximum"
            )
            f[f"{sk}_{tag}_c"] = fact(
                round(means[c][sk], 3),
                fmt_c(means[c][sk]),
                f"{label[c]}, mean daily maximum, {sname}",
            )
        if sk != "pre_monsoon":
            gaps.append(means[first][sk] - means[second][sk])
    f["narrow_gap"] = fact(
        round(max(gaps), 3), fmt_c(max(gaps)), "largest first-to-second gap outside the pre-monsoon"
    )

    # Steps 6-7: the verdicts, under the stated block interval and the independent-years one.
    def names(verdict_name: str, key: str = "verdict") -> list[str]:
        return [
            f"{label[c]} ≥{t} °C"
            for t in THRESHOLDS
            for c in CITIES
            if res[c][t][key] == verdict_name
        ]

    rises, falls, nones, sparse = (
        names("rise"),
        names("fall"),
        names("no clear change"),
        names("too sparse"),
    )
    s_rises, s_falls, s_nones = (
        names("rise", "sen_verdict"),
        names("fall", "sen_verdict"),
        names("no clear change", "sen_verdict"),
    )
    both = [n for n in falls if n in s_falls]
    f["n_series"] = fact(
        len(CITIES) * len(THRESHOLDS),
        fmt_num(len(CITIES) * len(THRESHOLDS)),
        "city x threshold series",
    )
    f["n_tested"] = fact(len(tested), fmt_num(len(tested)), "series with enough hot days to test")
    f["n_rise"] = fact(len(rises), fmt_num(len(rises)), "series called a rise, block interval")
    f["n_fall"] = fact(len(falls), fmt_num(len(falls)), "series called a fall, block interval")
    f["n_none"] = fact(len(nones), fmt_num(len(nones)), "series called no clear change, block")
    f["n_sparse"] = fact(len(sparse), fmt_num(len(sparse)), "series too sparse to test")
    f["fall_series"] = fact(falls, join_names(falls), "series called a fall, block interval")
    f["rise_series"] = fact(rises, join_names(rises), "series called a rise, block interval")
    f["sparse_series"] = fact(sparse, join_names(sparse), "series too sparse to test")
    f["sen_n_rise"] = fact(
        len(s_rises), fmt_num(len(s_rises)), "series called a rise, Sen interval"
    )
    f["sen_n_fall"] = fact(
        len(s_falls), fmt_num(len(s_falls)), "series called a fall, Sen interval"
    )
    f["sen_n_none"] = fact(len(s_nones), fmt_num(len(s_nones)), "no clear change, Sen interval")
    f["sen_fall_series"] = fact(s_falls, join_names(s_falls), "series called a fall, Sen interval")
    f["sen_rise_series"] = fact(s_rises, join_names(s_rises), "series called a rise, Sen interval")
    f["n_fall_both"] = fact(len(both), fmt_num(len(both)), "series called a fall under both")
    f["fall_both_series"] = fact(both, join_names(both), "series called a fall under both")

    higher = [
        f"{label[c]} ≥{t} °C"
        for t in THRESHOLDS
        for c in CITIES
        if (c, t) in tested and res[c][t]["late"] > res[c][t]["early"]
    ]
    f["n_late_higher"] = fact(
        len(higher), fmt_num(len(higher)), "tested series whose late-period mean is above early"
    )
    f["late_higher_series"] = fact(
        higher, join_names(higher), "tested series whose late-period mean is above early"
    )

    # Why the block bootstrap: measured autocorrelation of the detrended counts.
    acs = [res[c][t]["autocorr"] for c, t in tested]
    f["ac_min"] = fact(round(min(acs), 3), fmt_signed(min(acs), 2), "lowest lag-1 autocorrelation")
    f["ac_max"] = fact(round(max(acs), 3), fmt_signed(max(acs), 2), "highest lag-1 autocorrelation")

    # Multiple testing: chance that at least one of n independent tests flags under no change.
    alpha = 1 - CONFIDENCE
    chance_any = 1 - (1 - alpha) ** len(tested)
    f["chance_any"] = fact(
        round(chance_any, 3),
        fmt_pct(chance_any, 0),
        "chance of at least one false flag in all tests",
    )
    f["chance_expected"] = fact(
        round(alpha * len(tested), 3), fmt_num(alpha * len(tested), 1), "expected false flags"
    )

    def at_zero_from_below(c: str, t: int) -> bool:
        lo, hi = res[c][t]["interval"]
        return res[c][t]["verdict"] == "no clear change" and lo < 0 and hi == 0

    edge = [(c, t) for c, t in tested if at_zero_from_below(c, t)]
    f["n_edge"] = fact(
        len(edge),
        fmt_num(len(edge)),
        "no-clear-change series whose interval ends exactly at zero from below",
    )
    flagged = [(c, t) for c, t in tested if res[c][t]["mk_p"] < MK_ALPHA]
    f["n_mk_flagged"] = fact(
        len(flagged),
        fmt_num(len(flagged)),
        "tested series with Mann-Kendall p below the flag level",
    )
    up = [1 for c, t in flagged if res[c][t]["mk_s"] > 0]
    f["n_mk_up"] = fact(len(up), fmt_num(len(up)), "of those, series trending upward")
    return f


def build_doc(
    data: dict[str, tuple[list[str], list[float | None]]],
    sources: list[dict],
    cells: dict[str, tuple[float, float, float]],
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict:
    res = {c: {t: analyse(*data[c], t, resamples=resamples) for t in THRESHOLDS} for c in CITIES}
    series: dict[str, dict] = {}
    for t in (40, 35):
        for c, (name, _, _) in CITIES.items():
            series[f"{c}_{t}"] = _series(f"{name} ≥{t} °C", "days", res[c][t]["counts"])
    for t in (40, 35):
        for c, (name, _, _) in CITIES.items():
            r = res[c][t]
            if r["verdict"] != "too sparse":
                slope, icpt = r["fit"]
                line = [round(icpt + slope * y, 2) for y in YEARS]
                series[f"{c}_{t}_trend"] = _series(f"{name} ≥{t} °C trend", "days", line)
    td, vd = data[LEAD]
    window = hot_days(td, vd, 35, months=APR_JUN)
    total = res[LEAD][35]["counts"]
    rest = [None if a is None or b is None else a - b for a, b in zip(total, window, strict=True)]
    name = CITIES[LEAD][0]
    series[f"{LEAD}_35_aprjun"] = _series(f"{name} ≥35 °C, April to June", "days", window)
    series[f"{LEAD}_35_rest"] = _series(f"{name} ≥35 °C, other months", "days", rest)
    for c, (cname, _, _) in CITIES.items():
        means = year_means(*data[c], SEASONS["pre_monsoon"][1])
        vals = [None if m is None else round(m, 2) for m in means]
        series[f"{c}_tmax_pre"] = _series(f"{cname} March to May mean high", "°C", vals)
    return {
        "id": STORY_ID,
        "title": "India's heat",
        "x": "year",
        "sources": sources,
        "series": series,
        "facts": compute_facts(data, res, sources, cells, resamples),
    }


def check_raw_hashes(sources: list[dict]) -> None:
    """Refuse a raw file that is missing, or differs from the SHA-256 recorded at fetch time."""
    for c in CITIES:
        matches = [s for s in sources if s["url"] == request_url(c)]
        if len(matches) != 1:
            raise common.ContractError(f"{c}: no single recorded source for its request URL")
        path = raw_path(c)
        if not path.exists():
            raise common.ContractError(f"{path.name} is missing; fetch again")
        if common.sha256_file(path) != matches[0]["sha256"]:
            raise common.ContractError(
                f"{path.name} differs from the recorded SHA-256; fetch again"
            )


def build(resamples: int = BOOTSTRAP_RESAMPLES) -> dict:
    sources = common.load_sources(STORY_ID)
    check_raw_hashes(sources)
    data = {c: read_daily(raw_path(c)) for c in CITIES}
    cells = {c: read_cell(raw_path(c)) for c in CITIES}
    return build_doc(data, sources, cells, resamples=resamples)
