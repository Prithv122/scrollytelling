"""The heat story: hot-day counting, trend maths, the decision rule, and byte-identical builds.

Fixtures are tiny files in Open-Meteo's response layout (``tests/fixtures/heat_*.json``). The
build tests use a synthetic full-length response per city, written once into a temp folder, so
nothing touches the network or the real ``data/raw`` folder.
"""

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

import pytest

from storydata import common
from storydata.stories import heat

FIXTURES = Path(__file__).parent / "fixtures"
PAGE = Path(__file__).parents[1] / "public" / "heat.html"
SOURCES = [
    {
        "name": "Open-Meteo Historical Weather API, ERA5-Land, Delhi",
        "url": "https://example.test/archive",
        "licence": "CC BY 4.0",
        "licence_url": "https://example.test/licence",
        "retrieved": "2026-10-20",
        "sha256": "0" * 64,
        "bytes": 1,
    }
]


def _fixture(name: str):
    return heat.read_daily(FIXTURES / name)


def _year(year: int, value: float = 30.0, nulls: int = 0):
    """Every day of ``year`` at ``value``, the first ``nulls`` of them null."""
    days = [date(year, 1, 1) + timedelta(i) for i in range(heat.days_in_year(year))]
    return [d.isoformat() for d in days], [None if i < nulls else value for i in range(len(days))]


# --- counting ---------------------------------------------------------------------------------


def test_threshold_is_inclusive_and_null_is_skipped():
    times, values = _fixture("heat_edge_days.json")
    assert values[3] is None
    # 35.0 counts at 35; 34.9 does not; 40.0 counts at 40; 39.9 does not; the null counts as nothing
    assert heat.hot_days(times, values, 35, years=[1980, 1981], max_missing=400) == [1, 3]
    assert heat.hot_days(times, values, 40, years=[1980, 1981], max_missing=400) == [0, 2]


def test_a_year_with_too_many_missing_days_is_null_not_short():
    times, values = _year(1981, 36.0, nulls=10)
    assert heat.hot_days(times, values, 35, years=[1981]) == [355]  # 10 missing: still counted
    times, values = _year(1981, 36.0, nulls=11)
    assert heat.hot_days(times, values, 35, years=[1981]) == [None]  # 11 missing: null


def test_days_absent_from_the_file_count_as_missing():
    times, values = _year(1981)
    assert heat.hot_days(times[:300], values[:300], 35, years=[1981]) == [None]
    assert heat.hot_days([], [], 35, years=[1981]) == [None]


def test_a_complete_year_with_no_hot_days_is_zero_not_null():
    times, values = _year(1981, 30.0)
    assert heat.hot_days(times, values, 35, years=[1981]) == [0]


def test_months_filter_counts_only_those_months():
    times, values = _year(1981, 36.0)
    assert heat.hot_days(times, values, 35, years=[1981], months=(4, 5, 6)) == [30 + 31 + 30]


def test_missing_days_total():
    times, values = _year(1981, nulls=4)
    assert heat.missing_days(times, values) == sum(map(heat.days_in_year, heat.YEARS)) - 361


def test_season_means_and_month_profile():
    times, values = _fixture("heat_seasons.json")
    m = heat.season_means(times, values)
    assert m["winter"] == 20.0
    assert m["pre_monsoon"] == pytest.approx(39.0)
    assert m["monsoon"] == 30.0  # the null July day is skipped
    assert m["post_monsoon"] == 25.0
    profile = heat.month_profile(times, values, 35, n_years=2)
    assert profile[3] == 1.0  # April: one hot day in each of two years
    assert sum(profile) == 1.0


def test_year_means_need_enough_days():
    times, values = _year(1981, 33.0)
    assert heat.year_means(times, values, (3, 4, 5), years=[1981]) == [33.0]
    assert heat.year_means(times[:100], values[:100], (3, 4, 5), years=[1981]) == [None]


# --- trend and tests --------------------------------------------------------------------------


def test_theil_sen_recovers_an_exact_line():
    xs = list(range(10))
    slope, intercept = heat.theil_sen(xs, [2 * x + 1 for x in xs])
    assert slope == 2.0 and intercept == 1.0


def test_theil_sen_shrugs_off_an_outlier_and_skips_nulls():
    xs = list(range(11))
    ys = [2.0 * x + 1 for x in xs]
    ys[5] = 500.0
    ys[8] = None
    slope, intercept = heat.theil_sen([float(x) for x in xs], ys)
    assert slope == 2.0 and intercept == 1.0


def test_theil_sen_needs_two_distinct_points():
    assert heat.theil_sen([1.0], [3.0]) is None
    assert heat.theil_sen([1.0, 2.0], [None, 3.0]) is None


def test_mann_kendall_monotone_series():
    s, p = heat.mann_kendall([float(i) for i in range(10)])
    assert s == 45  # all 45 pairs rise
    assert 0 < p < 0.001
    s, p = heat.mann_kendall([float(-i) for i in range(10)])
    assert s == -45 and p < 0.001


def test_mann_kendall_flat_and_trendless_series():
    assert heat.mann_kendall([3.0] * 12) == (0, 1.0)
    s, p = heat.mann_kendall([1.0, 3.0, 2.0, 3.0, 1.0, 2.0, 3.0, 1.0])
    assert abs(s) <= 4 and p > 0.5


def test_mann_kendall_skips_nulls():
    assert heat.mann_kendall([1.0, None, 2.0, 3.0]) == heat.mann_kendall([1.0, 2.0, 3.0])


def _noisy(n=46, slope=0.0, seed=1):
    rng = random.Random(seed)
    return [float(max(0, round(20 + slope * i + rng.gauss(0, 6)))) for i in range(n)]


def test_bootstrap_is_deterministic_for_a_seed():
    xs = [float(y) for y in heat.YEARS]
    ys = _noisy()
    a = heat.bootstrap_interval(xs, ys, resamples=200, seed=7)
    b = heat.bootstrap_interval(xs, ys, resamples=200, seed=7)
    c = heat.bootstrap_interval(xs, ys, resamples=200, seed=8)
    assert a == b
    assert a != c


def test_bootstrap_interval_orders_and_brackets_the_estimate():
    xs = [float(y) for y in heat.YEARS]
    ys = _noisy(slope=0.5)
    lo, hi = heat.bootstrap_interval(xs, ys, resamples=300)
    slope = heat.theil_sen(xs, ys)[0]
    assert lo <= slope <= hi


def test_bootstrap_flat_and_perfect_series():
    xs = [float(y) for y in heat.YEARS]
    assert heat.bootstrap_interval(xs, [0.0] * len(xs), resamples=50) == (0.0, 0.0)
    line = [2.0 * i for i in range(len(xs))]
    assert heat.bootstrap_interval(xs, line, resamples=50) == (2.0, 2.0)
    assert heat.bootstrap_interval([1.0], [1.0]) is None


def test_period_mean_skips_nulls_and_uses_inclusive_bounds():
    years = [1980, 1981, 1982, 1983]
    assert heat.period_mean(years, [1.0, 2.0, None, 9.0], 1980, 1982) == 1.5
    assert heat.period_mean(years, [None, None, 1.0, 2.0], 1980, 1981) is None


@pytest.mark.parametrize(
    ("mean", "interval", "expected"),
    [
        (10.0, (0.1, 2.0), "rise"),
        (10.0, (-2.0, -0.1), "fall"),
        (10.0, (-1.0, 1.0), "no clear change"),
        (10.0, (0.0, 2.0), "no clear change"),  # an interval that touches zero includes it
        (10.0, (-2.0, 0.0), "no clear change"),
        (0.99, (0.5, 2.0), "too rare"),  # under one day a year on average: not tested
        (1.0, (0.5, 2.0), "rise"),
        (10.0, None, "too rare"),
    ],
)
def test_decision_rule(mean, interval, expected):
    assert heat.verdict(mean, interval) == expected


def test_decision_rule_text_matches_the_constants():
    assert f"{heat.CONFIDENCE:.0%}" == "95%"
    assert heat.CONFIDENCE == 0.95 and heat.RARE_MEAN_DAYS == 1.0
    assert "entirely above" in heat.DECISION_RULE and "includes zero" in heat.DECISION_RULE


# --- formatting -------------------------------------------------------------------------------


def test_signed_formats():
    assert heat.fmt_signed(3.14) == "+3.1"
    assert heat.fmt_signed(-0.44) == heat.MINUS + "0.4"
    assert heat.fmt_signed(-0.04) == "0.0"  # rounds to zero: no sign
    assert heat.fmt_interval(-0.4, 2.2) == f"{heat.MINUS}0.4 to +2.2"
    assert heat.fmt_p(0.0004) == "<0.001" and heat.fmt_p(0.0314) == "0.031"
    assert heat.join_names(["A"]) == "A"
    assert heat.join_names(["A", "B", "C"]) == "A, B and C"
    assert heat.join_names([]) == "none"
    assert heat.long_date("2026-10-20") == "20 October 2026"


# --- fetch ------------------------------------------------------------------------------------


def test_request_url_pins_model_period_timezone_and_point():
    url = heat.request_url("delhi")
    assert url.startswith("https://archive-api.open-meteo.com/v1/archive?")
    for part in (
        "latitude=28.6139",
        "longitude=77.2090",
        "start_date=1980-01-01",
        "end_date=2025-12-31",
        "daily=temperature_2m_max",
        "timezone=Asia%2FKolkata",
        "models=era5_land",
    ):
        assert part in url


def test_coordinates_have_four_decimals_and_sit_in_india():
    for key, (label, lat, lon) in heat.CITIES.items():
        assert label and key.isalpha()
        assert round(lat, 4) == lat and round(lon, 4) == lon
        assert 8 < lat < 36 and 68 < lon < 98


def test_fetch_saves_the_response_unmodified_and_records_one_source_per_city(tmp_path, monkeypatch):
    body = b'{"daily": {"time": [], "temperature_2m_max": []}}\n'
    urls = []

    def fake_download(url, dest, **_):
        urls.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return dest

    monkeypatch.setattr(common, "RAW_DIR", tmp_path)
    monkeypatch.setattr(common, "download", fake_download)
    monkeypatch.setattr(heat.time, "sleep", lambda _: None)
    sources = heat.fetch()
    assert [s.url for s in sources] == urls
    assert len(sources) == len(heat.CITIES)
    for key in heat.CITIES:
        assert (tmp_path / "heat" / f"{key}.json").read_bytes() == body
    assert {s.licence for s in sources} == {"CC BY 4.0"}
    assert all(s.sha256 == common.sha256_file(tmp_path / "heat" / "delhi.json") for s in sources)


# --- the build --------------------------------------------------------------------------------


def _synthetic_response(index: int) -> dict:
    rng = random.Random(index)
    times, values = [], []
    day = date(heat.FIRST_YEAR, 1, 1)
    while day.year <= heat.LAST_YEAR:
        season = 8 * math.sin((day.timetuple().tm_yday - 80) / 365 * 2 * math.pi)
        drift = 0.03 * (day.year - heat.FIRST_YEAR)
        values.append(round(31 + 2.5 * index + season + drift + rng.gauss(0, 1.8), 1))
        times.append(day.isoformat())
        day += timedelta(1)
    return {
        "latitude": 28.6,
        "longitude": 77.2,
        "elevation": 200.0,
        "timezone": "Asia/Kolkata",
        "daily_units": {"time": "iso8601", heat.DAILY_VARIABLE: "°C"},
        "daily": {"time": times, heat.DAILY_VARIABLE: values},
    }


@pytest.fixture(scope="module")
def raw_dir(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("raw")
    for i, key in enumerate(heat.CITIES):
        (folder / f"{key}.json").write_text(json.dumps(_synthetic_response(i)), encoding="utf-8")
    return folder


@pytest.fixture
def patched(raw_dir, monkeypatch):
    monkeypatch.setattr(heat, "raw_path", lambda city: raw_dir / f"{city}.json")
    monkeypatch.setattr(common, "load_sources", lambda story_id, *a, **k: SOURCES)


def test_build_gives_a_valid_document(patched):
    doc = heat.build(resamples=25)
    common.validate_story(doc)
    assert doc["id"] == "heat" and doc["x"] == "year"
    years = [y for y, _ in doc["series"]["delhi_40"]["values"]]
    assert years == [str(y) for y in heat.YEARS]
    for key, s in doc["series"].items():
        assert [y for y, _ in s["values"]] == years, key
    for city in heat.CITIES:
        assert f"{city}_35" in doc["series"] and f"{city}_40" in doc["series"]
        assert f"{city}_tmax_pre" in doc["series"]
    assert all(f["display"].strip() for f in doc["facts"].values())
    assert doc["facts"]["thr_40"]["display"] == "40 °C"


def test_build_is_byte_identical_across_runs(patched, tmp_path):
    first = common.write_story(heat.build(resamples=25), tmp_path / "a")
    second = common.write_story(heat.build(resamples=25), tmp_path / "b")
    assert first.read_bytes() == second.read_bytes()


def test_series_counts_agree_with_the_raw_days(patched, raw_dir):
    doc = heat.build(resamples=10)
    times, values = heat.read_daily(raw_dir / "delhi.json")
    expected = {}
    for t, v in zip(times, values, strict=True):
        if v >= 40:
            expected[int(t[:4])] = expected.get(int(t[:4]), 0) + 1
    got = {int(y): n for y, n in doc["series"]["delhi_40"]["values"]}
    assert got == {y: expected.get(y, 0) for y in heat.YEARS}
    split = doc["series"]["delhi_35_aprjun"]["values"], doc["series"]["delhi_35_rest"]["values"]
    whole = doc["series"]["delhi_35"]["values"]
    assert [a[1] + b[1] for a, b in zip(*split, strict=True)] == [n for _, n in whole]


def test_trend_series_is_the_fitted_line(patched):
    doc = heat.build(resamples=10)
    ys = [n for _, n in doc["series"]["delhi_35"]["values"]]
    slope, icpt = heat.theil_sen([float(y) for y in heat.YEARS], ys)
    line = doc["series"]["delhi_35_trend"]["values"]
    assert line[0][1] == pytest.approx(icpt + slope * heat.FIRST_YEAR, abs=0.005)
    assert doc["facts"]["delhi_35_slope"]["value"] == pytest.approx(slope * 10, abs=0.001)


def test_rare_series_are_not_tested(patched):
    doc = heat.build(resamples=10)
    for key in ("ci", "slope", "p"):
        for city in heat.CITIES:
            f = doc["facts"][f"{city}_40_{key}"]
            if doc["facts"][f"{city}_40_verdict"]["value"] == "too rare":
                assert f["display"] == "n/a" and f["value"] is None
            else:
                assert f["display"] != "n/a"


def test_year_with_missing_days_becomes_null_in_the_series(raw_dir, tmp_path, monkeypatch):
    for city in heat.CITIES:
        doc = json.loads((raw_dir / f"{city}.json").read_text(encoding="utf-8"))
        if city == "delhi":
            vals = doc["daily"][heat.DAILY_VARIABLE]
            for i in range(11):  # 11 null days at the start of 1980
                vals[i] = None
        (tmp_path / f"{city}.json").write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(heat, "raw_path", lambda city: tmp_path / f"{city}.json")
    monkeypatch.setattr(common, "load_sources", lambda story_id, *a, **k: SOURCES)
    doc = heat.build(resamples=10)
    values = doc["series"]["delhi_40"]["values"]
    assert values[0] == ["1980", None] and values[1][1] is not None
    common.validate_story(doc)


# --- the page ---------------------------------------------------------------------------------


@pytest.mark.skipif(not PAGE.exists(), reason="page not written yet")
def test_page_footer_lists_the_coordinates_used():
    html = PAGE.read_text(encoding="utf-8")
    for label, lat, lon in heat.CITIES.values():
        assert label in html
        assert f"{lat:.4f}" in html and f"{lon:.4f}" in html
    for part in ("era5_land", heat.TIMEZONE, heat.LICENCE_URL, "Mann", "entirely above"):
        assert part in html
