"""``air``: monthly PM2.5 at the U.S. embassy and consulate monitors in five Indian metros.

Source: the hourly PM2.5 files that the U.S. Department of State and EPA publish through AirNow
(the "EmbassyHistorical" archive, one file per city and year). Each city has one reference-grade
monitor, so a city's line is that monitor's line, not a city-wide average.

Pure functions do the work (``clean_hours`` -> ``monthly_table`` -> ``align`` ->
``compute_facts`` -> ``build_doc``); ``fetch`` and ``build`` are thin wrappers that touch the
network and the disk.
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import polars as pl

from storydata import common
from storydata.common import fact, fmt_mult, fmt_num, fmt_pct

STORY_ID = "air"
ARCHIVE_URL = "https://files.airnowtech.org/airnow/EmbassyHistorical"
LICENCE = "Public domain (U.S. Government work, 17 U.S.C. 105)"
LICENCE_URL = "https://www.law.cornell.edu/uscode/text/17/105"
UNIT = "µg/m³"

# series key -> (archive folder, label, first year, last year in the archive at retrieval)
CITIES: dict[str, tuple[str, str, int, int]] = {
    "delhi": ("NewDelhi", "Delhi", 2015, 2026),
    "mumbai": ("Mumbai", "Mumbai", 2015, 2026),
    "kolkata": ("Kolkata", "Kolkata", 2015, 2025),
    "chennai": ("Chennai", "Chennai", 2015, 2026),
    "hyderabad": ("Hyderabad", "Hyderabad", 2015, 2026),
}
FOLDER_TO_KEY = {folder: key for key, (folder, *_rest) in CITIES.items()}

# Cleaning and coverage rules (restated in the page footer).
MIN_COVERAGE = 0.5  # a city-month needs at least this share of its hours, else null
MAX_PLAUSIBLE = 1000.0  # ug/m3; a higher hourly reading is treated as implausible
FIRST_MONTH = "2016-01"  # first month of the first full calendar year in every city's record
ROUND = 1  # decimals kept for monthly means in the JSON

# Guideline values, ug/m3. WHO global air quality guidelines 2021; India NAAQS 2009 (CPCB).
WHO_ANNUAL, WHO_24H, NAAQS_ANNUAL, NAAQS_24H = 5, 15, 40, 60

MONTH_NAMES = list(calendar.month_name)  # index 1..12


# --- fetch -------------------------------------------------------------------------------


def _url(folder: str, year: int) -> str:
    return f"{ARCHIVE_URL}/{folder}/{year}/{folder}_PM2.5_{year}_YTD.csv"


def raw_dir() -> Path:
    return common.RAW_DIR / STORY_ID


def fetch() -> list[common.Source]:
    sources: list[common.Source] = []
    for _key, (folder, label, y0, y1) in CITIES.items():
        for year in range(y0, y1 + 1):
            url = _url(folder, year)
            dest = raw_dir() / url.rsplit("/", 1)[1]
            if not dest.exists():
                common.download(url, dest)
            sources.append(
                common.make_source(
                    name=f"{label} US mission PM2.5, hourly, {year}",
                    url=url,
                    licence=LICENCE,
                    licence_url=LICENCE_URL,
                    path=dest,
                )
            )
    return sources


# --- pure cleaning and aggregation -------------------------------------------------------


def read_hourly(path: Path, city: str) -> pl.DataFrame:
    """One AirNow yearly file -> rows of (city, ym, stamp, value, qc). Local time as published."""
    raw = pl.read_csv(path, infer_schema_length=0)
    return raw.select(
        pl.lit(city).alias("city"),
        (pl.col("Year") + "-" + pl.col("Month")).alias("ym"),
        (pl.col("Year") + "-" + pl.col("Month") + "-" + pl.col("Day") + " " + pl.col("Hour")).alias(
            "stamp"
        ),
        pl.col("Raw Conc.").cast(pl.Float64, strict=False).alias("value"),
        pl.col("QC Name").alias("qc"),
    )


def clean_hours(df: pl.DataFrame) -> pl.DataFrame:
    """Keep one reading per city-hour that is flagged Valid, non-negative and plausible.

    Drops: repeated hour stamps (clock-change artefacts in the archive; the first is kept), any
    QC flag other than ``Valid`` (Missing carries the -999 sentinel, Invalid, Suspect), and values
    that are null, negative or above ``MAX_PLAUSIBLE``.
    """
    return (
        df.unique(subset=["city", "stamp"], keep="first", maintain_order=True)
        .filter(pl.col("qc") == "Valid")
        .filter(pl.col("value").is_not_null() & (pl.col("value") >= 0))
        .filter(pl.col("value") <= MAX_PLAUSIBLE)
    )


def hours_in_month(ym: str) -> int:
    year, month = int(ym[:4]), int(ym[5:7])
    return calendar.monthrange(year, month)[1] * 24


def monthly_table(clean: pl.DataFrame, min_coverage: float = MIN_COVERAGE) -> pl.DataFrame:
    """Per city-month: valid hours, coverage and mean. The mean is null below ``min_coverage``."""
    agg = (
        clean.group_by(["city", "ym"])
        .agg(pl.len().alias("hours"), pl.col("value").mean().alias("raw_mean"))
        .sort(["city", "ym"])
    )
    total = [hours_in_month(ym) for ym in agg["ym"].to_list()]
    agg = agg.with_columns(pl.Series("hours_in_month", total, dtype=pl.Int64))
    agg = agg.with_columns((pl.col("hours") / pl.col("hours_in_month")).alias("coverage"))
    # Compare in integers so that exactly 50% of the hours still counts.
    ok = pl.col("hours") * 1_000_000 >= pl.col("hours_in_month") * round(min_coverage * 1_000_000)
    return agg.with_columns(pl.when(ok).then(pl.col("raw_mean")).otherwise(None).alias("mean"))


def month_range(first: str, last: str) -> list[str]:
    out, y, m = [], int(first[:4]), int(first[5:7])
    while f"{y:04d}-{m:02d}" <= last:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def previous_month(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y - 1:04d}-12" if m == 1 else f"{y:04d}-{m - 1:02d}"


def align(table: pl.DataFrame, grid: Sequence[str], cities: Sequence[str]) -> dict[str, list]:
    """city -> list of monthly means on ``grid`` (rounded; ``None`` where the rule gave null)."""
    out: dict[str, list] = {}
    for city in cities:
        sub = table.filter(pl.col("city") == city)
        by_month = dict(zip(sub["ym"].to_list(), sub["mean"].to_list(), strict=True))
        out[city] = [
            None if by_month.get(ym) is None else round(by_month[ym], ROUND) for ym in grid
        ]
    return out


# --- facts -------------------------------------------------------------------------------


def _ug(x: float) -> str:
    return f"{fmt_num(x)} {UNIT}"


def _month_label(ym: str) -> str:
    return f"{MONTH_NAMES[int(ym[5:7])]} {ym[:4]}"


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs)


def _calendar_avg(values: Sequence, grid: Sequence[str], month: int, only=None) -> float:
    xs = [
        v
        for v, ym in zip(values, grid, strict=True)
        if v is not None and int(ym[5:7]) == month and (only is None or ym in only)
    ]
    return _mean(xs)


def winter_means(values: Sequence, grid: Sequence[str]) -> dict[int, float]:
    """November to January mean, keyed by the November's year; seasons with a gap are skipped."""
    by = dict(zip(grid, values, strict=True))
    out: dict[int, float] = {}
    for ym in grid:
        if ym[5:7] != "11":
            continue
        y = int(ym[:4])
        trio = [by.get(ym), by.get(f"{y}-12"), by.get(f"{y + 1}-01")]
        if all(v is not None for v in trio):
            out[y] = _mean(trio)
    return out


def annual_means(values: Sequence, grid: Sequence[str]) -> dict[int, float]:
    """Mean of the twelve monthly means, for calendar years in which all twelve exist."""
    by = dict(zip(grid, values, strict=True))
    out: dict[int, float] = {}
    for y in sorted({int(ym[:4]) for ym in grid}):
        months = [by.get(f"{y}-{m:02d}") for m in range(1, 13)]
        if all(v is not None for v in months):
            out[y] = _mean(months)
    return out


def compute_facts(
    series: dict[str, list], grid: Sequence[str], *, retrieved: str, rows_kept: int, rows_seen: int
) -> dict[str, dict]:
    delhi = series["delhi"]
    f: dict[str, dict] = {}

    def put(key: str, value, display: str, what: str) -> None:
        f[key] = fact(value, display, what)

    # Guidelines and the span of the story.
    put("who_annual", WHO_ANNUAL, _ug(WHO_ANNUAL), "WHO 2021 annual PM2.5 guideline level")
    put("who_24h", WHO_24H, _ug(WHO_24H), "WHO 2021 24-hour PM2.5 guideline level")
    put("naaqs_annual", NAAQS_ANNUAL, _ug(NAAQS_ANNUAL), "India NAAQS annual PM2.5 standard (CPCB)")
    put("naaqs_24h", NAAQS_24H, _ug(NAAQS_24H), "India NAAQS 24-hour PM2.5 standard (CPCB)")
    put("data_start", grid[0], _month_label(grid[0]), "first month in the series")
    put("data_end", grid[-1], _month_label(grid[-1]), "last full month in Delhi's record")
    put("months_total", len(grid), fmt_num(len(grid)), "months on the x grid")
    put("retrieved", retrieved, _long_date(retrieved), "date the source files were retrieved")

    # Delhi's year.
    peak_i = max(range(len(grid)), key=lambda i: -1 if delhi[i] is None else delhi[i])
    put("delhi_peak_value", delhi[peak_i], _ug(delhi[peak_i]), "Delhi's highest monthly mean")
    put("delhi_peak_month", grid[peak_i], _month_label(grid[peak_i]), "month of that highest mean")
    for name, month in (("nov", 11), ("dec", 12), ("jan", 1), ("aug", 8)):
        avg = _calendar_avg(delhi, grid, month)
        put(
            f"delhi_{name}_avg",
            round(avg, 1),
            _ug(avg),
            f"Delhi, average of all {MONTH_NAMES[month]} monthly means in the series",
        )
    winter = _mean([_calendar_avg(delhi, grid, m) for m in (11, 12, 1)])
    monsoon = _mean([_calendar_avg(delhi, grid, m) for m in (7, 8, 9)])
    put(
        "delhi_winter_avg",
        round(winter, 1),
        _ug(winter),
        "Delhi, mean of the November, December and January calendar-month averages",
    )
    put(
        "delhi_monsoon_avg",
        round(monsoon, 1),
        _ug(monsoon),
        "Delhi, mean of the July, August and September calendar-month averages",
    )
    put(
        "winter_vs_monsoon",
        round(winter / monsoon, 2),
        fmt_mult(winter / monsoon),
        "Delhi winter average divided by monsoon average",
    )

    # Delhi against the guidelines (monthly means; the guidelines are annual or 24-hour).
    have = [v for v in delhi if v is not None]
    over_24 = sum(v > NAAQS_24H for v in have)
    over_annual = sum(v > NAAQS_ANNUAL for v in have)
    under_who_24 = sum(v <= WHO_24H for v in have)
    put("delhi_months", len(have), fmt_num(len(have)), "months with a Delhi mean")
    put(
        "delhi_months_over_naaqs24",
        over_24,
        fmt_num(over_24),
        "Delhi months whose mean is above the India 24-hour standard",
    )
    put(
        "delhi_months_over_naaqs24_share",
        round(over_24 / len(have), 3),
        fmt_pct(over_24 / len(have), 0),
        "share of Delhi months whose mean is above the India 24-hour standard",
    )
    put(
        "delhi_months_over_naaqs_annual",
        over_annual,
        fmt_num(over_annual),
        "Delhi months whose mean is above the India annual standard",
    )
    put(
        "delhi_months_under_who24",
        under_who_24,
        fmt_num(under_who_24),
        "Delhi months whose mean is at or below the WHO 24-hour guideline",
    )

    # Delhi against the other metros, over the months where all five have a mean.
    keys = list(series)
    common_months = {ym for i, ym in enumerate(grid) if all(series[k][i] is not None for k in keys)}
    put(
        "common_months",
        len(common_months),
        fmt_num(len(common_months)),
        "months in which all five monitors have a mean",
    )
    top = dict.fromkeys(keys, 0)
    for i, ym in enumerate(grid):
        if ym in common_months:
            top[max(keys, key=lambda k: series[k][i])] += 1
    put(
        "delhi_top_months",
        top["delhi"],
        fmt_num(top["delhi"]),
        "common months in which Delhi has the highest mean of the five",
    )
    put(
        "kolkata_top_months",
        top["kolkata"],
        fmt_num(top["kolkata"]),
        "common months in which Kolkata has the highest mean of the five",
    )
    jf = sum(
        1
        for i, ym in enumerate(grid)
        if ym in common_months
        and ym[5:7] in ("01", "02")
        and max(keys, key=lambda k: series[k][i]) == "kolkata"
    )
    put(
        "kolkata_top_janfeb",
        jf,
        fmt_num(jf),
        "common months among Kolkata's highest that fall in January or February",
    )
    for k in keys:
        avg = _calendar_avg(series[k], grid, 12, only=common_months)
        put(
            f"dec_{k}",
            round(avg, 1),
            _ug(avg),
            f"{CITIES[k][1]}, average of the December means in the common months",
        )
    mum_aug = _calendar_avg(series["mumbai"], grid, 8, only=common_months)
    put(
        "aug_mumbai",
        round(mum_aug, 1),
        _ug(mum_aug),
        "Mumbai, average of the August means in the common months",
    )

    # Winters: November to January, one number per season.
    w = winter_means(delhi, grid)
    years = sorted(w)
    low = min(years, key=lambda y: w[y])
    high = max(years, key=lambda y: w[y])
    put(
        "winters_n", len(years), fmt_num(len(years)), "Delhi winters (Nov-Jan) with all three means"
    )
    put(
        "winter_first_year", years[0], str(years[0]), "year of the first complete winter's November"
    )
    put(
        "winter_last_year", years[-1], str(years[-1]), "year of the last complete winter's November"
    )
    put(
        "winter_first", round(w[years[0]], 1), _ug(w[years[0]]), "Delhi mean, first complete winter"
    )
    put(
        "winter_last", round(w[years[-1]], 1), _ug(w[years[-1]]), "Delhi mean, last complete winter"
    )
    put("winter_low", round(w[low], 1), _ug(w[low]), "Delhi mean, lowest winter")
    put("winter_low_year", low, str(low), "year of the November of the lowest winter")
    put("winter_high", round(w[high], 1), _ug(w[high]), "Delhi mean, highest winter")
    put("winter_high_year", high, str(high), "year of the November of the highest winter")

    # Calendar years with all twelve monthly means.
    a = annual_means(delhi, grid)
    ay = sorted(a)
    a_low = min(ay, key=lambda y: a[y])
    put("delhi_annual_n", len(ay), fmt_num(len(ay)), "Delhi calendar years with all twelve means")
    put("delhi_annual_first_year", ay[0], str(ay[0]), "first such year")
    put(
        "delhi_annual_first",
        round(a[ay[0]], 1),
        _ug(a[ay[0]]),
        "Delhi mean of monthly means, first such year",
    )
    put("delhi_annual_last_year", ay[-1], str(ay[-1]), "last such year")
    put(
        "delhi_annual_last",
        round(a[ay[-1]], 1),
        _ug(a[ay[-1]]),
        "Delhi mean of monthly means, last such year",
    )
    drop = 1 - a[ay[-1]] / a[ay[0]]
    put(
        "delhi_annual_drop",
        round(drop, 3),
        fmt_pct(abs(drop), 0),
        "fall (or rise, see sign) from first to last such year",
    )
    put("delhi_annual_low_year", a_low, str(a_low), "such year with the lowest mean")
    put(
        "delhi_annual_low",
        round(a[a_low], 1),
        _ug(a[a_low]),
        "Delhi mean of monthly means, lowest such year",
    )
    put(
        "delhi_annual_x_who",
        round(a[ay[-1]] / WHO_ANNUAL, 2),
        fmt_mult(a[ay[-1]] / WHO_ANNUAL),
        "last such year's mean divided by the WHO annual guideline",
    )

    # Coverage and gaps.
    for k in keys:
        n = sum(v is not None for v in series[k])
        put(
            f"cov_{k}",
            n,
            f"{n} of {len(grid)}",
            f"{CITIES[k][1]}: months with a mean, of all months",
        )
        put(
            f"cov_{k}_share",
            round(n / len(grid), 3),
            fmt_pct(n / len(grid), 0),
            f"{CITIES[k][1]}: share of months with a mean",
        )
    last_mk = max(
        (
            i
            for i, ym in enumerate(grid)
            if series["mumbai"][i] is not None or series["kolkata"][i] is not None
        ),
        default=0,
    )
    put(
        "mk_last_month",
        grid[last_mk],
        _month_label(grid[last_mk]),
        "last month in which Mumbai or Kolkata has a mean",
    )
    put(
        "rows_kept_share",
        round(rows_kept / rows_seen, 3),
        fmt_pct(rows_kept / rows_seen, 0),
        "share of hourly rows in the series months that pass the cleaning rules",
    )
    return f


def _long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTH_NAMES[d.month]} {d.year}"


# --- build -------------------------------------------------------------------------------


def _load_clean(sources: list[dict]) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Read every recorded file (checking its SHA-256); return (all rows, cleaned rows)."""
    frames = []
    for s in sorted(sources, key=lambda s: s["url"]):
        path = raw_dir() / s["url"].rsplit("/", 1)[1]
        if common.sha256_file(path) != s["sha256"]:
            raise common.ContractError(
                f"{path.name} differs from the recorded SHA-256; fetch again"
            )
        folder = s["url"].split("/")[-3]
        frames.append(read_hourly(path, FOLDER_TO_KEY[folder]))
    rows = pl.concat(frames)
    return rows, clean_hours(rows)


def build_doc(rows: pl.DataFrame, clean: pl.DataFrame, sources: list[dict]) -> dict:
    table = monthly_table(clean)
    delhi_months = table.filter(pl.col("city") == "delhi")["ym"].to_list()
    last = previous_month(max(delhi_months))
    grid = month_range(FIRST_MONTH, last)
    keys = list(CITIES)
    series = align(table, grid, keys)

    in_grid = pl.col("ym").is_in(grid)
    rows_seen = rows.unique(subset=["city", "stamp"], keep="first").filter(in_grid).height
    rows_kept = clean.filter(in_grid).height
    facts = compute_facts(
        series,
        grid,
        retrieved=max(s["retrieved"] for s in sources),
        rows_kept=rows_kept,
        rows_seen=rows_seen,
    )
    return {
        "id": STORY_ID,
        "title": "India's air",
        "x": "month",
        "sources": [
            {
                k: s[k]
                for k in ("name", "url", "licence", "licence_url", "retrieved", "sha256", "bytes")
            }
            for s in sorted(sources, key=lambda s: s["url"])
        ],
        "series": {
            k: {
                "label": CITIES[k][1],
                "unit": UNIT,
                "values": [[ym, v] for ym, v in zip(grid, series[k], strict=True)],
            }
            for k in keys
        },
        "facts": facts,
    }


def build() -> dict:
    sources = common.load_sources(STORY_ID)
    rows, clean = _load_clean(sources)
    return build_doc(rows, clean, sources)
