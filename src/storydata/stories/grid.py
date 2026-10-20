"""``grid``: India's electricity generation by source, from Ember's monthly data (CC BY 4.0).

Pure functions turn the long-format table into a wide monthly table (``wide_from_long``), then
into facts (``compute_facts``) and the story document (``build_doc``). ``fetch`` and ``build`` are
thin wrappers that touch the network and the disk.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from storydata import common
from storydata.common import fact, fmt_mult, fmt_num, fmt_pct

CSV_URL = (
    "https://storage.googleapis.com/emb-prod-bkt-publicdata/public-downloads/"
    "monthly_full_release_long_format.csv"
)
DATASET_URL = "https://ember-energy.org/data/monthly-electricity-data/"
LICENCE_URL = "https://ember-energy.org/creative-commons/"
RAW_NAME = "monthly_full_release_long_format.csv"

COUNTRY_CODE = "IND"
CATEGORY = "Electricity generation"
UNIT = "TWh"

# Dataset variable -> wide column. Gas also takes "Other Fossil"; clean is solar, wind, hydro,
# nuclear, bioenergy and other renewables.
VARIABLES = {
    "Total Generation": "total",
    "Coal": "coal",
    "Gas": "gas",
    "Other Fossil": "other_fossil",
    "Solar": "solar",
    "Wind": "wind",
    "Hydro": "hydro",
    "Nuclear": "nuclear",
    "Bioenergy": "bioenergy",
    "Other Renewables": "other_renewables",
}
SERIES = {  # key -> (label, unit); this is the order in the JSON
    "total": ("Total generation", "TWh"),
    "coal": ("Coal", "TWh"),
    "gas": ("Gas and other fossil", "TWh"),
    "clean": ("Clean (non-fossil)", "TWh"),
    "solar": ("Solar", "TWh"),
    "wind": ("Wind", "TWh"),
    "hydro": ("Hydro", "TWh"),
}
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
MONSOON = (6, 7, 8, 9)
ROUND = 3  # decimals kept for TWh values in the JSON
TOLERANCE_TWH = 0.05  # coal + gas + clean must match the dataset's total within this


def raw_path() -> Path:
    return common.RAW_DIR / "grid" / RAW_NAME


def fetch() -> list[common.Source]:
    """Download the CSV; the source records its URL (the dataset page is linked in the footer)."""
    dest = common.download(CSV_URL, raw_path())
    return [
        common.make_source(
            name="Ember monthly electricity data",
            url=CSV_URL,
            licence="CC BY 4.0",
            licence_url=LICENCE_URL,
            path=dest,
        )
    ]


def read_india(path: Path) -> pl.DataFrame:
    """Scan the big CSV lazily and keep only India's generation rows in TWh."""
    return (
        pl.scan_csv(path, infer_schema=False)
        .filter(
            (pl.col("ISO 3 code") == COUNTRY_CODE)
            & (pl.col("Category") == CATEGORY)
            & (pl.col("Unit") == UNIT)
            & pl.col("Variable").is_in(list(VARIABLES))
        )
        .select("Date", "Variable", "Value")
        .collect()
    )


def wide_from_long(long: pl.DataFrame) -> pl.DataFrame:
    """Rows of (Date, Variable, Value) -> one row per month with the SERIES columns (TWh).

    Sorted by month, so the result does not depend on the order of the input rows.
    """
    df = long.select(
        pl.col("Date").cast(pl.String).str.slice(0, 7).alias("month"),
        pl.col("Variable"),
        pl.col("Value").cast(pl.Float64),
    ).filter(pl.col("Variable").is_in(list(VARIABLES)))
    if df.is_empty():
        raise ValueError("no India generation rows found")
    wide = (
        df.sort("month", "Variable")
        .pivot(on="Variable", index="month", values="Value", aggregate_function="first")
        .sort("month")
    )
    missing = [v for v in VARIABLES if v not in wide.columns]
    if missing:
        raise ValueError(f"dataset is missing variables: {missing}")
    wide = wide.rename(VARIABLES)
    if wide.null_count().sum_horizontal().item() > 0:
        raise ValueError("India generation table has gaps; refusing to guess")
    return wide.select(
        "month",
        "total",
        "coal",
        (pl.col("gas") + pl.col("other_fossil")).alias("gas"),
        (
            pl.col("solar")
            + pl.col("wind")
            + pl.col("hydro")
            + pl.col("nuclear")
            + pl.col("bioenergy")
            + pl.col("other_renewables")
        ).alias("clean"),
        "solar",
        "wind",
        "hydro",
    )


def _label(month: str) -> str:
    return f"{MONTHS[int(month[5:7]) - 1]} {month[:4]}"


def shown(value: float) -> int:
    """The whole-TWh number the page prints for ``value``, so sums of shown numbers add up."""
    return int(fmt_num(value).replace(",", ""))


def _join_and(items: list[str]) -> str:
    return (
        "none" if not items else ", ".join(items[:-1]) + (" and " if items[1:] else "") + items[-1]
    )


def _sum(col: list[float], months: list[str], pred) -> float:
    return sum(v for v, m in zip(col, months, strict=True) if pred(m))


def compute_facts(wide: pl.DataFrame) -> dict[str, dict]:
    """Every number the prose uses. Calendar-year facts use the first and last *complete* years."""
    months = wide["month"].to_list()
    c = {k: wide[k].to_list() for k in SERIES}
    for i, m in enumerate(months):  # the three source groups must add up to the total
        gap = abs(c["coal"][i] + c["gas"][i] + c["clean"][i] - c["total"][i])
        if gap > TOLERANCE_TWH:
            raise ValueError(f"{m}: coal + gas + clean differ from total by {gap:.3f} TWh")

    counts: dict[str, int] = {}
    for m in months:
        counts[m[:4]] = counts.get(m[:4], 0) + 1
    full = sorted(y for y, n in counts.items() if n == 12)
    if len(full) < 2:
        raise ValueError("need at least two complete calendar years")
    yb, yl = full[0], full[-1]
    yp = str(int(yl) - 1)
    if yp not in full:
        raise ValueError("the year before the last complete year is not complete")

    def year(key: str, y: str) -> float:
        return _sum(c[key], months, lambda m: m[:4] == y)

    def share(key: str, y: str) -> float:
        return year(key, y) / year("total", y)

    def pct_fact(value: float, what: str, *, signed: bool = False) -> dict:
        return fact(round(value, 6), fmt_pct(value if signed else abs(value)), what)

    f: dict[str, dict] = {}
    f["year_base"] = fact(int(yb), yb, "first complete calendar year in the data")
    f["year_last"] = fact(int(yl), yl, "last complete calendar year in the data")
    f["year_prev"] = fact(int(yp), yp, "the year before the last complete year")
    last_m = months[-1]
    f["data_end"] = fact(last_m, _label(last_m), "latest month in the data")

    tb, tl = year("total", yb), year("total", yl)
    f["total_base_twh"] = fact(round(tb, 3), fmt_num(tb), "total generation, base year, TWh")
    f["total_last_twh"] = fact(round(tl, 3), fmt_num(tl), "total generation, last year, TWh")
    f["total_growth_pct"] = pct_fact(tl / tb - 1, "total generation, last year vs base year")
    # Added TWh and shares of the increase use the whole-TWh numbers the page shows, so a reader's
    # subtraction matches. Other percentages and multiples use the unrounded data.
    add_total = shown(tl) - shown(tb)
    f["total_add_twh"] = fact(
        add_total, fmt_num(add_total), "added generation, TWh (rounded totals)"
    )

    sb, sl = year("solar", yb), year("solar", yl)
    f["solar_base_twh"] = fact(round(sb, 3), fmt_num(sb), "solar generation, base year, TWh")
    f["solar_last_twh"] = fact(round(sl, 3), fmt_num(sl), "solar generation, last year, TWh")
    f["solar_mult"] = fact(round(sl / sb, 6), fmt_mult(sl / sb), "solar, last year / base year")
    add_solar = shown(sl) - shown(sb)
    f["solar_add_twh"] = fact(add_solar, fmt_num(add_solar), "added solar, TWh (rounded totals)")
    f["solar_share_base"] = pct_fact(share("solar", yb), "solar share of generation, base year")
    f["solar_share_last"] = pct_fact(share("solar", yl), "solar share of generation, last year")
    f["solar_of_growth"] = pct_fact(
        add_solar / add_total, "solar's added TWh as a share of all added TWh, base to last year"
    )
    i_rec = max(range(len(months)), key=lambda i: (c["solar"][i], months[i]))
    f["solar_record_twh"] = fact(
        round(c["solar"][i_rec], ROUND), fmt_num(c["solar"][i_rec], 1), "record solar month, TWh"
    )
    f["solar_record_month"] = fact(months[i_rec], _label(months[i_rec]), "month of that record")

    cb, cl, cp = year("coal", yb), year("coal", yl), year("coal", yp)
    f["coal_base_twh"] = fact(round(cb, 3), fmt_num(cb), "coal generation, base year, TWh")
    f["coal_last_twh"] = fact(round(cl, 3), fmt_num(cl), "coal generation, last year, TWh")
    add_coal = shown(cl) - shown(cb)
    f["coal_add_twh"] = fact(
        add_coal, fmt_num(abs(add_coal)), "coal change, TWh (signed, rounded totals)"
    )
    f["coal_change_pct"] = pct_fact(cl / cb - 1, "coal change, base to last year (signed)")
    f["coal_of_growth"] = pct_fact(
        add_coal / add_total, "coal's change as a share of all added TWh (signed)"
    )
    dips = [
        y
        for y in full
        if str(int(y) - 1) in full and year("coal", y) < year("coal", str(int(y) - 1))
    ]
    f["coal_dip_years"] = fact(
        [int(y) for y in dips], _join_and(dips), "complete years in which coal fell year on year"
    )
    f["coal_prev_twh"] = fact(round(cp, 3), fmt_num(cp), "coal generation, year before last, TWh")
    f["coal_yoy_pct"] = pct_fact(cl / cp - 1, "coal, last year vs the year before (signed)")
    f["coal_share_base"] = pct_fact(share("coal", yb), "coal share of generation, base year")
    f["coal_share_last"] = pct_fact(share("coal", yl), "coal share of generation, last year")
    f["clean_share_base"] = pct_fact(share("clean", yb), "clean share of generation, base year")
    f["clean_share_last"] = pct_fact(share("clean", yl), "clean share of generation, last year")

    # Year to date in the unfinished year, against the same months a year earlier.
    n = int(last_m[5:7])
    ly = last_m[:4]
    if n < 12 and str(int(ly) - 1) in counts:
        py = str(int(ly) - 1)

        def ytd(key: str, y: str) -> float:
            return _sum(c[key], months, lambda m: m[:4] == y and int(m[5:7]) <= n)

        label = f"{MONTHS[0]} to {MONTHS[n - 1]}" if n > 1 else MONTHS[0]
        f["ytd_label"] = fact(label, label, "months of the unfinished year in the data")
        f["ytd_year"] = fact(int(ly), ly, "the unfinished year")
        f["ytd_coal_pct"] = pct_fact(
            ytd("coal", ly) / ytd("coal", py) - 1,
            "coal, year to date vs the same months a year earlier (signed)",
        )
        f["ytd_total_pct"] = pct_fact(
            ytd("total", ly) / ytd("total", py) - 1,
            "total generation, year to date vs the same months a year earlier (signed)",
        )
        d = ytd("solar", ly) - ytd("solar", py)
        f["ytd_solar_add_twh"] = fact(round(d, 3), fmt_num(d), "added solar, year to date, TWh")

    # Seasonality in the last complete year: monsoon months (June to September) vs the rest.
    def season(key: str, in_monsoon: bool) -> float:
        def pick(m: str) -> bool:
            return m[:4] == yl and (int(m[5:7]) in MONSOON) == in_monsoon

        return _sum(c[key], months, pick) / _sum(c["total"], months, pick)

    for key in ("clean", "coal"):
        for tag, flag, what in (("monsoon", True, "June to September"), ("rest", False, "other")):
            f[f"{key}_share_{tag}"] = pct_fact(
                season(key, flag), f"{key} share of generation, {what} months of the last year"
            )
    yl_idx = [i for i, m in enumerate(months) if m[:4] == yl]
    for key in ("hydro", "wind"):
        hi = max(yl_idx, key=lambda i: (c[key][i], months[i]))
        lo = min(yl_idx, key=lambda i: (c[key][i], months[i]))
        f[f"{key}_peak_twh"] = fact(round(c[key][hi], ROUND), fmt_num(c[key][hi], 1), "peak month")
        f[f"{key}_peak_month"] = fact(months[hi], _label(months[hi]), f"{key} peak month")
        f[f"{key}_low_twh"] = fact(round(c[key][lo], ROUND), fmt_num(c[key][lo], 1), "lowest month")
        f[f"{key}_low_month"] = fact(months[lo], _label(months[lo]), f"{key} lowest month")
    return f


def build_doc(wide: pl.DataFrame, sources: list[dict]) -> dict:
    months = wide["month"].to_list()
    series = {
        key: {
            "label": label,
            "unit": unit,
            "values": [
                [m, round(v, ROUND)] for m, v in zip(months, wide[key].to_list(), strict=True)
            ],
        }
        for key, (label, unit) in SERIES.items()
    }
    facts = compute_facts(wide)
    y, m, d = sources[0]["retrieved"].split("-")
    shown = f"{int(d)} {MONTHS[int(m) - 1]} {y}"
    facts["retrieved"] = fact(sources[0]["retrieved"], shown, "date the raw file was downloaded")
    return {
        "id": "grid",
        "title": "India's grid",
        "x": "month",
        "sources": sources,
        "series": series,
        "facts": facts,
    }


def build() -> dict:
    """Build the document from the raw file, refusing one that is not the recorded download."""
    sources = common.load_sources("grid")
    path = raw_path()
    if common.sha256_file(path) != sources[0]["sha256"]:
        raise common.ContractError(f"{path.name} differs from the recorded SHA-256; fetch again")
    return build_doc(wide_from_long(read_india(path)), sources)
