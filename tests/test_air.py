import calendar
import copy
import json
import re
import shutil
import subprocess
from datetime import date
from itertools import pairwise
from pathlib import Path

import polars as pl
import pytest

from storydata import common
from storydata.stories import air

FIXTURES = Path(__file__).parent / "fixtures"
HEADER = (
    "Site,Parameter,Date (LT),Year,Month,Day,Hour,NowCast Conc.,AQI,AQI Category,"
    "Raw Conc.,Conc. Unit,Duration,QC Name"
)
UG = "µg/m³"
OLD = "2020-01-01"  # a retrieval date that is not today


def _frame(rows):
    """rows: (city, ym, stamp, value, qc) -> the frame ``read_hourly`` returns."""
    return pl.DataFrame(
        rows,
        schema=["city", "ym", "stamp", "value", "qc"],
        orient="row",
        schema_overrides={"value": pl.Float64},
    )


def _month_rows(city, ym, n_valid, value=10.0):
    total = air.hours_in_month(ym)
    return [
        (
            city,
            ym,
            f"{ym}-{i // 24 + 1:02d} {i % 24:02d}",
            value,
            "Valid" if i < n_valid else "Missing",
        )
        for i in range(total)
    ]


# --- reading and cleaning -----------------------------------------------------------------


def test_read_hourly_uses_the_real_layout():
    df = air.read_hourly(FIXTURES / "air_NewDelhi_PM2.5_2021_YTD.csv", "delhi")
    assert df.columns == ["city", "ym", "stamp", "value", "qc"]
    assert df.height == 12
    assert set(df["ym"]) == {"2021-01", "2021-02"}
    assert df["stamp"][0] == "2021-01-01 00"


def test_clean_hours_drops_sentinels_flags_and_impossible_values():
    df = air.read_hourly(FIXTURES / "air_NewDelhi_PM2.5_2021_YTD.csv", "delhi")
    clean = air.clean_hours(df)
    # kept: 200, 100, 0, 1000 (the bound itself), the first 09:00 reading (60) and February's 20
    assert sorted(clean["value"].to_list()) == [0.0, 20.0, 60.0, 100.0, 200.0, 1000.0]
    assert (clean["qc"] == "Valid").all()


def test_clean_hours_keeps_first_of_a_repeated_hour():
    df = air.read_hourly(FIXTURES / "air_NewDelhi_PM2.5_2021_YTD.csv", "delhi")
    nine = air.clean_hours(df).filter(pl.col("stamp") == "2021-01-01 09")
    assert nine["value"].to_list() == [60.0]


# --- coverage rule and monthly means ------------------------------------------------------


def test_month_at_49_percent_is_null_and_at_50_percent_has_a_mean():
    ym = "2021-02"  # 672 hours; half is 336
    assert air.hours_in_month(ym) == 672
    below = air.monthly_table(air.clean_hours(_frame(_month_rows("delhi", ym, 335))))
    at = air.monthly_table(air.clean_hours(_frame(_month_rows("delhi", ym, 336))))
    assert below["hours"][0] == 335
    assert below["mean"][0] is None
    assert at["hours"][0] == 336
    assert at["mean"][0] == 10.0
    assert at["coverage"][0] == pytest.approx(0.5)


def test_monthly_mean_is_the_mean_of_valid_hours_only():
    rows = _month_rows("delhi", "2021-02", 400, value=30.0)
    rows[0] = ("delhi", "2021-02", rows[0][2], 90.0, "Valid")
    rows[1] = ("delhi", "2021-02", rows[1][2], 999.0, "Invalid")
    table = air.monthly_table(air.clean_hours(_frame(rows)))
    assert table["hours"][0] == 399
    assert table["mean"][0] == pytest.approx((90.0 + 398 * 30.0) / 399)


def test_months_are_separate_per_city():
    rows = _month_rows("delhi", "2021-02", 672, 100.0) + _month_rows("mumbai", "2021-02", 672, 20.0)
    table = air.monthly_table(air.clean_hours(_frame(rows)))
    got = dict(zip(table["city"].to_list(), table["mean"].to_list(), strict=True))
    assert got == {"delhi": 100.0, "mumbai": 20.0}


# --- grid and alignment -------------------------------------------------------------------


def test_month_range_and_previous_month_cross_year_ends():
    assert air.month_range("2016-11", "2017-02") == ["2016-11", "2016-12", "2017-01", "2017-02"]
    assert air.previous_month("2017-01") == "2016-12"
    assert air.previous_month("2017-09") == "2017-08"


def test_align_puts_cities_on_one_grid_with_nulls_and_rounding():
    rows = (
        _month_rows("delhi", "2021-01", 744, 10.04)
        + _month_rows("delhi", "2021-03", 744, 12.0)
        + _month_rows("mumbai", "2021-02", 100, 50.0)  # below 50%: null
        + _month_rows("mumbai", "2021-03", 744, 8.0)
    )
    table = air.monthly_table(air.clean_hours(_frame(rows)))
    grid = air.month_range("2021-01", "2021-03")
    out = air.align(table, grid, ["delhi", "mumbai", "kolkata"])
    assert out["delhi"] == [10.0, None, 12.0]
    assert out["mumbai"] == [None, None, 8.0]
    assert out["kolkata"] == [None, None, None]
    assert all(len(v) == len(grid) for v in out.values())


# --- facts --------------------------------------------------------------------------------


def _toy_series():
    """Two years, 2016 and 2017; 2017 is 2016 scaled by 0.8."""
    grid = air.month_range("2016-01", "2017-12")
    year = {
        "delhi": [300, 150, 80, 60, 50, 40, 30, 20, 40, 100, 200, 220],
        "mumbai": [100, 90, 60, 40, 30, 20, 15, 10, 20, 60, 100, 110],
        "kolkata": [200, 120, 70, 50, 40, 30, 25, 20, 30, 70, 150, 230],
        "chennai": [50, 40, 30, 20, 20, 25, 25, 20, 20, 40, 60, 60],
        "hyderabad": [70, 60, 60, 50, 40, 30, 25, 25, 30, 60, 90, 95],
    }
    series = {k: [float(v) for v in y] + [round(v * 0.8, 1) for v in y] for k, y in year.items()}
    return grid, series


DAYS = {k: (100, 60, 3) for k in air.CITIES}  # (counted days, above 60, at or below 15)


def _facts(series, grid, days=None, **kw):
    kw = {"retrieved": "2026-10-20", "rows_kept": 97, "rows_seen": 100, **kw}
    return air.compute_facts(series, grid, days=days or DAYS, **kw)


def test_compute_facts_on_a_toy_series():
    grid, series = _toy_series()
    series["delhi"][3] = None  # a gap in April 2016
    f = _facts(series, grid)
    assert f["delhi_peak_value"]["display"] == f"300 {UG}"
    assert f["delhi_peak_month"]["display"] == "January 2016"
    # Calendar averages over both years: Jan = (300 + 240) / 2, Nov = (200 + 160) / 2
    assert f["delhi_jan_avg"]["value"] == 270.0
    assert f["delhi_nov_avg"]["display"] == f"180 {UG}"
    assert f["winters_n"]["value"] == 1  # Nov 2016 to Jan 2017 only
    assert f["winter_first"]["value"] == pytest.approx(220.0)
    assert f["delhi_annual_n"]["value"] == 1  # 2016 has the gap
    assert f["delhi_annual_last_year"]["display"] == "2017"
    assert f["delhi_annual_last"]["value"] == pytest.approx(86.0)
    assert f["common_months"]["value"] == 23  # the gap month is excluded
    assert f["common_last_month"]["display"] == "December 2017"
    tops = [f[f"{k}_top_months"]["value"] for k in air.CITIES]
    assert sum(tops) == 23
    assert f["cov_delhi"]["display"] == "23 of 24"
    assert f["cov_delhi_share"]["display"] == "96%"
    assert f["delhi_last_month"]["display"] == "December 2017"
    assert f["rows_kept_share"]["display"] == "97%"
    assert f["retrieved"]["display"] == "20 October 2026"
    assert f["naaqs_24h"]["value"] == 60
    assert f["who_annual"]["value"] == 5


def test_method_constants_are_facts_taken_from_the_code():
    grid, series = _toy_series()
    f = _facts(series, grid)
    assert f["day_min_hours"]["value"] == air.MIN_DAY_HOURS == 18
    assert f["hours_per_day"]["value"] == air.HOURS_PER_DAY
    assert f["month_min_share"]["display"] == "50%"
    assert f["max_plausible"]["display"] == f"1,000 {UG}"
    assert f["missing_sentinel"]["display"] == "-999"
    assert f["utc_offset"]["display"] == "5.5"
    assert (f["cities_n"]["display"], f["other_cities_n"]["display"]) == ("five", "four")
    assert f["months_per_year"]["display"] == "twelve"
    assert f["recent_years"]["display"] == "three"


# --- daily means: the guidelines are 24-hour values ---------------------------------------


def _day_rows(city, day, n_valid, value):
    return [
        (city, day[:7], f"{day} {h:02d}", value, "Valid" if h < n_valid else "Missing")
        for h in range(24)
    ]


def test_a_day_needs_enough_valid_hours():
    rows = (
        _day_rows("delhi", "2021-03-01", 17, 100.0)  # one hour short: not counted
        + _day_rows("delhi", "2021-03-02", 18, 100.0)  # exactly the minimum: counted
        + _day_rows("delhi", "2021-03-03", 24, 100.0)
    )
    days = air.daily_table(air.clean_hours(_frame(rows)))
    assert days["day"].to_list() == ["2021-03-02", "2021-03-03"]
    assert days["hours"].to_list() == [18, 24]


def test_days_above_and_within_the_limits_are_counted_strictly():
    rows = (
        _day_rows("delhi", "2021-03-01", 24, 60.0)  # exactly India's standard: not above it
        + _day_rows("delhi", "2021-03-02", 24, 60.5)  # above
        + _day_rows("delhi", "2021-03-03", 24, 15.0)  # exactly the WHO level: within it
        + _day_rows("delhi", "2021-03-04", 24, 15.5)  # not within
        + _day_rows("mumbai", "2021-03-01", 24, 5.0)
    )
    days = air.daily_table(air.clean_hours(_frame(rows)))
    counts = air.day_counts(days, ["delhi", "mumbai", "kolkata"])
    assert counts == {"delhi": (4, 1, 1), "mumbai": (1, 0, 1), "kolkata": (0, 0, 0)}


def test_daily_facts_carry_counts_and_shares():
    grid, series = _toy_series()
    f = _facts(series, grid, days={**DAYS, "delhi": (3735, 2132, 63)})
    assert f["days_valid_delhi"]["display"] == "3,735"
    assert f["days_over_naaqs_delhi"]["display"] == "2,132"
    assert f["days_over_naaqs_share_delhi"]["display"] == "57%"
    assert f["days_under_who_delhi"]["display"] == "63"
    assert f["days_under_who_share_delhi"]["display"] == "1.7%"


def test_a_valid_flagged_sentinel_is_still_dropped():
    assert air.MISSING_SENTINEL == -999.0
    rows = [("delhi", "2021-03", "2021-03-01 00", air.MISSING_SENTINEL, "Valid")]
    assert air.clean_hours(_frame(rows)).height == 0


def test_the_fixture_missing_rows_carry_the_sentinel():
    df = air.read_hourly(FIXTURES / "air_NewDelhi_PM2.5_2021_YTD.csv", "delhi")
    assert df.filter(pl.col("qc") == "Missing")["value"].to_list() == [air.MISSING_SENTINEL]


# --- yearly means: direction words cannot contradict the numbers --------------------------


def _yearly(factors, gaps=()):
    """Delhi series, one calendar year per factor (2016, 2017, ...); ``gaps`` = (year, month)."""
    grid = air.month_range("2016-01", f"{2015 + len(factors)}-12")
    delhi = [100.0 * factors[int(ym[:4]) - 2016] for ym in grid]
    for y, m in gaps:
        delhi[grid.index(f"{y}-{m:02d}")] = None
    series = {k: list(delhi) for k in air.CITIES}
    return grid, series


def test_the_change_against_the_highest_year_is_signed_and_the_word_follows_the_sign():
    grid, falling = _yearly([1.2, 1.0, 0.9])
    f = _facts(falling, grid)
    assert f["delhi_annual_high_year"]["display"] == "2016"
    assert f["delhi_annual_vs_high"]["value"] == pytest.approx(-0.25)
    assert f["delhi_annual_vs_high"]["display"] == "25% lower"
    assert f["delhi_annual_slope"]["value"] < 0
    assert f["delhi_annual_slope"]["display"].startswith("falls by ")

    grid, rising = _yearly([1.0, 1.1, 1.3])
    f = _facts(rising, grid)
    assert f["delhi_annual_high_year"]["display"] == "2018"
    assert f["delhi_annual_vs_high"]["value"] == 0  # the last year is the highest
    assert f["delhi_annual_slope"]["value"] > 0
    assert f["delhi_annual_slope"]["display"].startswith("rises by ")
    assert "delhi_annual_band_min" not in f  # nothing after the highest year


def test_change_words_come_from_the_sign():
    assert air._change(-0.218) == "22% lower"
    assert air._change(0.049) == "5% higher"
    assert air._change(0.0) == "0% different"


def test_the_band_after_the_highest_year_and_the_missing_years():
    grid, series = _yearly([1.3, 1.0, 1.1, 0.9, 1.05], gaps=[(2017, 5), (2019, 1)])
    f = _facts(series, grid)
    assert f["delhi_annual_n"]["value"] == 3  # 2016, 2018, 2020
    assert f["delhi_annual_missing"]["value"] == [2017, 2019]
    assert f["delhi_annual_missing"]["display"] == "2017 and 2019"
    assert f["delhi_annual_missing_n"]["display"] == "two"
    assert f["delhi_annual_band_from"]["display"] == "2018"
    assert f["delhi_annual_band_min"]["value"] == pytest.approx(105.0)
    assert f["delhi_annual_band_max"]["value"] == pytest.approx(110.0)


def test_join_reads_as_a_list():
    assert air._join([2019]) == "2019"
    assert air._join([2019, 2022]) == "2019 and 2022"
    assert air._join([2017, 2019, 2022]) == "2017, 2019 and 2022"
    assert [air._word(n) for n in (0, 2, 12, 13)] == ["zero", "two", "twelve", "13"]


def test_theil_sen_is_the_median_pairwise_slope_and_ignores_one_outlier():
    assert air.theil_sen([(0, 1.0), (1, 3.0), (2, 5.0), (3, 7.0)]) == pytest.approx(2.0)
    outlier = [(0, 1.0), (1, 3.0), (2, 5.0), (3, 7.0), (4, 9.0), (5, 100.0)]
    assert air.theil_sen(outlier) == pytest.approx(2.0, abs=0.5)
    assert air.theil_sen([(2016, 10.0), (2019, 4.0)]) == pytest.approx(-2.0)  # gaps in x are fine


def test_most_unusual_month_is_measured_against_the_same_calendar_month():
    grid = air.month_range("2016-01", "2019-12")
    values = [10.0] * 48
    values[grid.index("2018-07")] = 50.0
    ym, value, ratio = air.most_unusual_month(values, grid)
    assert (ym, value, ratio) == ("2018-07", 50.0, pytest.approx(5.0))
    assert air.most_unusual_month(values[:24], grid[:24]) is None  # too few other years


# --- reproducibility: a fetch keeps the date a file was first recorded --------------------


def test_fetch_keeps_the_recorded_date_of_an_unchanged_file(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(air, "CITIES", {"delhi": ("NewDelhi", "Delhi", 2021, 2023)})
    monkeypatch.setattr(air, "raw_dir", lambda: raw)
    kept, changed, unrecorded = (raw / f"NewDelhi_PM2.5_{y}_YTD.csv" for y in (2021, 2022, 2023))
    for path in (kept, changed, unrecorded):
        path.write_text(path.name, encoding="utf-8")
    recorded = [
        {"url": air._url("NewDelhi", 2021), "sha256": common.sha256_file(kept), "retrieved": OLD},
        {"url": air._url("NewDelhi", 2022), "sha256": "0" * 64, "retrieved": OLD},
    ]
    monkeypatch.setattr(common, "load_sources", lambda _id: recorded)
    monkeypatch.setattr(common, "download", lambda *a, **k: pytest.fail("must not download"))
    got = {s.url.rsplit("/", 1)[1]: s.retrieved for s in air.fetch()}
    assert got[kept.name] == OLD  # unchanged hash: the first date stays
    assert got[changed.name] == date.today().isoformat()  # changed bytes: stamped today
    assert got[unrecorded.name] == date.today().isoformat()  # not recorded before: today


def test_fetch_stamps_today_when_nothing_was_recorded(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(air, "CITIES", {"delhi": ("NewDelhi", "Delhi", 2021, 2021)})
    monkeypatch.setattr(air, "raw_dir", lambda: raw)
    (raw / "NewDelhi_PM2.5_2021_YTD.csv").write_text("x\n", encoding="utf-8")

    def none_recorded(_id):
        raise common.ContractError("no sources recorded")

    monkeypatch.setattr(common, "load_sources", none_recorded)
    (src,) = air.fetch()
    assert src.retrieved == date.today().isoformat()


# --- build: deterministic, hash-checked ---------------------------------------------------


def _write_year(path, site, months, thin=None):
    """A yearly file in the real layout. ``thin`` = {ym: number of hours written}."""
    thin = thin or {}
    lines = [HEADER]
    for ym in months:
        y, m = ym.split("-")
        for i in range(min(air.hours_in_month(ym), thin.get(ym, 10**6))):
            day, hour = i // 24 + 1, i % 24
            val = 20.0 + (int(m) % 12) * 10 + hour % 5 + (3 if site == "New Delhi" else 0)
            lines.append(
                f"{site},PM2.5 - Principal,{ym}-{day:02d} {hour:02d}:00,{y},{m},"
                f"{day:02d},{hour:02d},{val},50,Moderate,{val},UG/M3,1 Hr,Valid"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def raw_world(tmp_path, monkeypatch):
    """Five cities for 2016 and the first half of 2017: a raw dir plus the recorded sources."""
    raw = tmp_path / "raw" / "air"
    raw.mkdir(parents=True)
    sources = []
    for key, (folder, label, *_rest) in air.CITIES.items():
        site = "New Delhi" if key == "delhi" else label
        thin = {"2017-03": 300} if key == "kolkata" else {}  # 300 of 744 hours: below 50%
        for year, last in ((2016, 12), (2017, 6)):
            name = f"{folder}_PM2.5_{year}_YTD.csv"
            months = [f"{year}-{m:02d}" for m in range(1, last + 1)]
            _write_year(raw / name, site, months, thin)
            src = common.make_source(
                name=f"{label} {year}",
                url=f"{air.ARCHIVE_URL}/{folder}/{year}/{name}",
                licence=air.LICENCE,
                licence_url=air.LICENCE_URL,
                path=raw / name,
                retrieved="2026-10-20",
            )
            sources.append(src.__dict__)
    monkeypatch.setattr(air, "raw_dir", lambda: raw)
    monkeypatch.setattr(common, "load_sources", lambda _id: sources)
    return raw


def test_build_follows_the_contract_and_applies_the_coverage_rule(raw_world):
    doc = air.build()
    common.validate_story(doc)
    grid = [x for x, _y in doc["series"]["delhi"]["values"]]
    assert grid[0] == "2016-01"
    assert grid[-1] == "2017-05"  # Delhi's last month (June) is dropped
    kolkata = dict(doc["series"]["kolkata"]["values"])
    assert kolkata["2017-03"] is None
    assert kolkata["2017-02"] is not None
    assert doc["facts"]["cov_kolkata"]["display"] == "16 of 17"
    assert doc["facts"]["cov_delhi"]["display"] == "17 of 17"
    assert doc["facts"]["data_end"]["display"] == "May 2017"
    urls = [s["url"] for s in doc["sources"]]
    assert urls == sorted(urls)


def test_build_twice_gives_byte_identical_json(raw_world, tmp_path):
    pa = common.write_story(air.build(), tmp_path / "a")
    pb = common.write_story(air.build(), tmp_path / "b")
    assert pa.read_bytes() == pb.read_bytes()
    assert json.loads(pa.read_text(encoding="utf-8"))["id"] == "air"


def test_build_refuses_a_file_that_no_longer_matches_its_recorded_hash(raw_world):
    victim = sorted(raw_world.glob("Mumbai_*_2016_YTD.csv"))[0]
    victim.write_text(victim.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(common.ContractError, match="SHA-256"):
        air.build()


# --- claims: the direction and ranking words in the prose hold in the committed data ------

DATA = common.DATA_OUT_DIR / "air.json"
PAGE = common.PUBLIC_DIR / "air.html"
STORY_JS = common.PUBLIC_DIR / "js" / "stories" / "air.js"
WINTER = {11, 12, 1}


@pytest.fixture(scope="module")
def real():
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    values = {k: f["value"] for k, f in doc["facts"].items()}
    series = {k: dict(s["values"]) for k, s in doc["series"].items()}
    return doc, values, series


def _calendar_means(by_month):
    out: dict[int, list[float]] = {}
    for ym, v in by_month.items():
        if v is not None:
            out.setdefault(int(ym[5:7]), []).append(v)
    return {m: sum(xs) / len(xs) for m, xs in out.items()}


def _yearly_means(by_month):
    out = {}
    for y in sorted({int(ym[:4]) for ym in by_month}):
        xs = [by_month.get(f"{y}-{m:02d}") for m in range(1, 13)]
        if all(x is not None for x in xs):
            out[y] = sum(xs) / 12
    return out


def _has_rise_and_fall(seq):
    steps = [b - a for a, b in pairwise(seq)]
    return any(s > 0 for s in steps) and any(s < 0 for s in steps)


def test_seasonal_claims_hold(real):
    _, v, series = real
    cal = _calendar_means(series["delhi"])
    assert set(sorted(cal, key=cal.get, reverse=True)[:3]) == WINTER  # "the peak is winter"
    assert min(cal, key=cal.get) == 8  # "the trough ... August"
    assert int(v["delhi_peak_month"][5:7]) in WINTER
    assert v["delhi_winter_avg"] > v["delhi_monsoon_avg"] and v["winter_vs_monsoon"] > 1
    assert v["delhi_aug_avg"] < v["delhi_monsoon_avg"]
    by_year: dict[str, list[tuple[float, str]]] = {}
    for ym, x in series["delhi"].items():
        if x is not None:
            by_year.setdefault(ym[:4], []).append((x, ym))
    # "every year it climbs to a tall peak": each year's highest month is a winter month
    assert all(int(max(xs)[1][5:7]) in WINTER for xs in by_year.values())
    # "[the other monitors] also peak in winter"
    for k in ("mumbai", "kolkata", "chennai", "hyderabad"):
        cal_k = _calendar_means(series[k])
        assert max(cal_k, key=cal_k.get) in WINTER | {2}, k


def test_the_daily_counts_back_up_most_days_and_few_days(real):
    _, v, series = real
    days_in_grid = sum(calendar.monthrange(int(ym[:4]), int(ym[5:7]))[1] for ym in series["delhi"])
    assert 0 < v["days_valid_delhi"] <= days_in_grid
    assert (
        v["days_over_naaqs_delhi"] / v["days_valid_delhi"] > 0.5
    )  # "most days break India's limit"
    assert v["days_under_who_delhi"] / v["days_valid_delhi"] < 0.05  # "few meet the WHO's"
    assert v["days_under_who_delhi"] < v["days_over_naaqs_delhi"]
    for k in air.CITIES:
        assert v[f"days_over_naaqs_{k}"] <= v[f"days_valid_{k}"]
        assert v[f"days_under_who_{k}"] <= v[f"days_valid_{k}"]
        want = v[f"days_over_naaqs_{k}"] / v[f"days_valid_{k}"]
        assert v[f"days_over_naaqs_share_{k}"] == pytest.approx(want, abs=5e-4)
    assert v["day_min_hours"] == air.MIN_DAY_HOURS


def test_ranking_claims_hold(real):
    _, v, _ = real
    others = ("mumbai", "chennai", "hyderabad")
    assert all(v["delhi_top_months"] > v[f"{k}_top_months"] for k in ("kolkata", *others))
    assert v["delhi_top_months"] > v["common_months"] / 2  # "Delhi is the highest" in most months
    assert all(v["kolkata_top_months"] > v[f"{k}_top_months"] for k in others)  # nearest rival
    assert sum(v[f"{k}_top_months"] for k in air.CITIES) == v["common_months"]
    assert v["kolkata_top_janfeb"] <= v["kolkata_top_months"]
    order = ["delhi", "kolkata", "mumbai", "hyderabad", "chennai"]  # the order the prose lists
    decs = [v[f"dec_{k}"] for k in order]
    assert decs == sorted(decs, reverse=True)
    assert v["aug_mumbai"] < v["dec_mumbai"] < v["dec_delhi"]  # "same cycle, lower"
    shares = [v[f"cov_{k}_share"] for k in ("delhi", "hyderabad", "chennai", "kolkata", "mumbai")]
    assert shares == sorted(shares, reverse=True)  # listed from most to least complete
    assert v["who_annual"] < v["who_24h"] < v["naaqs_annual"] < v["naaqs_24h"]
    assert v["delhi_annual_x_who"] > 1


def test_the_end_of_the_comparison_matches_the_series(real):
    _, v, series = real
    for k in air.CITIES:
        last = max(ym for ym, x in series[k].items() if x is not None)
        assert v[f"{k}_last_month"] == last
    ends = [v[f"{k}_last_month"] for k in air.CITIES]
    assert v["common_last_month"] <= min(ends)  # nothing is compared after the first monitor ends
    assert v["mumbai_last_month"] < v["data_end"]  # "no averages after" it


def test_annual_claims_hold(real):
    _, v, series = real
    annual = _yearly_means(series["delhi"])
    years = sorted(annual)
    assert v["delhi_annual_n"] == len(years)
    assert v["delhi_annual_high_year"] == max(years, key=annual.get)  # "the highest ... is 2016"
    assert v["delhi_annual_low_year"] == 2020  # "the year of the COVID-19 lockdowns"
    assert v["delhi_annual_low_year"] == min(years, key=annual.get)
    first, last = years[0], years[-1]
    gaps = [y for y in range(first, last + 1) if y not in annual]
    assert v["delhi_annual_missing"] == gaps and v["delhi_annual_missing_n"] == len(gaps) > 0
    # "[2025] is 22% lower" than the highest year: signed, and the word agrees with the sign
    assert v["delhi_annual_vs_high"] < 0
    assert annual[last] < annual[v["delhi_annual_high_year"]]
    # "from 2017 on the yearly averages stay between ... with no steady direction"
    band = [y for y in years if y > v["delhi_annual_high_year"]]
    assert band[0] == v["delhi_annual_band_from"]
    assert max(annual[y] for y in band) == pytest.approx(v["delhi_annual_band_max"], abs=0.05)
    assert min(annual[y] for y in band) == pytest.approx(v["delhi_annual_band_min"], abs=0.05)
    assert v["delhi_annual_band_max"] < v["delhi_annual_high"]
    assert v["delhi_annual_band_min"] <= v["delhi_annual_last"] <= v["delhi_annual_band_max"]
    assert _has_rise_and_fall([annual[y] for y in band])
    slope = air.theil_sen([(y, annual[y]) for y in years])
    assert (slope < 0) == (v["delhi_annual_slope"] < 0)
    assert v["delhi_annual_slope"] == pytest.approx(slope, abs=0.01)


def test_winter_claims_hold(real):
    _, v, series = real
    winters = air.winter_means(list(series["delhi"].values()), list(series["delhi"]))
    ordered = [winters[y] for y in sorted(winters)]
    assert _has_rise_and_fall(ordered)  # "no steady change"
    assert v["winters_n"] == len(winters)
    assert v["winter_low"] == pytest.approx(min(ordered), abs=0.05)
    assert v["winter_high"] == pytest.approx(max(ordered), abs=0.05)
    assert v["winter_low"] < v["winter_first"] and v["winter_last"] < v["winter_high"]
    assert abs(v["winter_last"] - v["winter_first"]) / v["winter_first"] < 0.05  # "close"


def test_the_odd_month_is_the_most_unusual_one(real):
    doc, v, series = real
    grid = [x for x, _y in doc["series"]["delhi"]["values"]]
    found = {k: air.most_unusual_month([series[k][ym] for ym in grid], grid) for k in air.CITIES}
    ratios = {k: u[2] for k, u in found.items() if u}
    assert v["odd_ratio"] == pytest.approx(max(ratios.values()), abs=0.01)
    assert v["odd_ratio"] > 2  # "furthest from its usual pattern"
    assert series[v["odd_city"]][v["odd_month"]] == v["odd_value"]


# --- the story's chart states --------------------------------------------------------------


def test_every_step_domain_has_headroom_over_the_data(real):
    doc, v, _ = real
    tops = [float(t) for t in re.findall(r"domain: \[0, (\d+)\]", STORY_JS.read_text("utf-8"))]
    assert tops, "air.js declares no y domain"
    biggest = max(x for s in doc["series"].values() for _, x in s["values"] if x is not None)
    assert all(t >= biggest * 1.05 for t in tops)  # no line is cut off, and the peak has room
    assert all(t >= v["naaqs_24h"] for t in tops)  # the rule lines fit


def test_the_story_script_does_not_throw_for_a_missing_month(real, tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    doc, _, _ = real
    cut = copy.deepcopy(doc)
    # Mumbai's last-month fact points at a month the series no longer has a value for.
    cut["series"]["mumbai"]["values"] = [[x, None] for x, _ in cut["series"]["mumbai"]["values"]]
    work = tmp_path / "air_probe.json"
    work.write_text(json.dumps(cut), encoding="utf-8")
    code = (
        "import fs from 'node:fs';"
        f"import m from {json.dumps(STORY_JS.as_uri())};"
        f"const d = JSON.parse(fs.readFileSync({json.dumps(str(work))}, 'utf8'));"
        "const s = m(d); if (s.length < 6) process.exit(2);"
    )
    res = subprocess.run(
        [node, "--input-type=module", "-e", code], capture_output=True, text=True, check=False
    )
    assert res.returncode == 0, res.stderr


def test_the_page_says_fine_particles_not_fine_dust():
    html = PAGE.read_text(encoding="utf-8").lower() + STORY_JS.read_text("utf-8").lower()
    assert "fine dust" not in html
    assert "fine particles" in html
