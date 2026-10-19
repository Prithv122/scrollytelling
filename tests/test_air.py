import json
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


def test_compute_facts_on_a_toy_series():
    grid, series = _toy_series()
    series["delhi"][3] = None  # a gap in April 2016
    f = air.compute_facts(series, grid, retrieved="2026-10-20", rows_kept=97, rows_seen=100)
    assert f["delhi_peak_value"]["display"] == f"300 {UG}"
    assert f["delhi_peak_month"]["display"] == "January 2016"
    assert f["delhi_months"]["value"] == 23
    # Calendar averages over both years: Jan = (300 + 240) / 2, Nov = (200 + 160) / 2
    assert f["delhi_jan_avg"]["value"] == 270.0
    assert f["delhi_nov_avg"]["display"] == f"180 {UG}"
    assert f["winters_n"]["value"] == 1  # Nov 2016 to Jan 2017 only
    assert f["winter_first"]["value"] == pytest.approx(220.0)
    assert f["delhi_annual_n"]["value"] == 1  # 2016 has the gap
    assert f["delhi_annual_last_year"]["display"] == "2017"
    assert f["delhi_annual_last"]["value"] == pytest.approx(86.0)
    assert f["common_months"]["value"] == 23  # the gap month is excluded
    assert f["delhi_top_months"]["value"] + f["kolkata_top_months"]["value"] <= 23
    assert f["cov_delhi"]["display"] == "23 of 24"
    assert f["cov_delhi_share"]["display"] == "96%"
    assert f["rows_kept_share"]["display"] == "97%"
    assert f["retrieved"]["display"] == "20 October 2026"
    assert f["naaqs_24h"]["value"] == 60
    assert f["who_annual"]["value"] == 5


def test_months_over_the_standard_are_counted_strictly():
    grid, series = _toy_series()
    series["delhi"][4] = 60.0  # exactly the 24-hour standard: not above it
    f = air.compute_facts(series, grid, retrieved="2026-10-20", rows_kept=1, rows_seen=1)
    assert f["delhi_months_over_naaqs24"]["value"] == sum(v > 60 for v in series["delhi"])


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
    grid = [x for x, _ in doc["series"]["delhi"]["values"]]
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
