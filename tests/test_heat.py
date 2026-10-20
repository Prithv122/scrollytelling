"""The heat story: hot-day counting, trend maths, the decision rule, and byte-identical builds.

Fixtures are tiny files in Open-Meteo's response layout (``tests/fixtures/heat_*.json``). The
build tests use a synthetic full-length response per city, written once into a temp folder, so
nothing touches the network or the real ``data/raw`` folder.
"""

import json
import math
import random
import re
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

from storydata import common
from storydata.stories import heat

FIXTURES = Path(__file__).parent / "fixtures"
PAGE = Path(__file__).parents[1] / "public" / "heat.html"
DATA = Path(__file__).parents[1] / "public" / "data" / "heat.json"
JS = Path(__file__).parents[1] / "public" / "js" / "stories" / "heat.js"


def _sources(folder: Path) -> list[dict]:
    """One recorded source per city, with the real SHA-256 of the file in ``folder``."""
    return [
        {
            "name": f"Open-Meteo Historical Weather API, ERA5-Land, {heat.CITIES[c][0]}",
            "url": heat.request_url(c),
            "licence": "CC BY 4.0",
            "licence_url": "https://example.test/licence",
            "retrieved": "2026-10-20",
            "sha256": common.sha256_file(folder / f"{c}.json"),
            "bytes": (folder / f"{c}.json").stat().st_size,
        }
        for c in heat.CITIES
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
    ("share", "interval", "expected"),
    [
        (1.0, (0.1, 2.0), "rise"),
        (1.0, (-2.0, -0.1), "fall"),
        (1.0, (-1.0, 1.0), "no clear change"),
        (1.0, (0.0, 2.0), "no clear change"),  # an interval that touches zero includes it
        (1.0, (-2.0, 0.0), "no clear change"),
        (0.49, (0.5, 2.0), "too sparse"),  # a hot day in under half of the years: not tested
        (0.5, (0.5, 2.0), "rise"),
        (1.0, None, "too sparse"),
        (1.0, (0.0, 0.0), "too sparse"),  # a degenerate interval cannot detect anything
    ],
)
def test_decision_rule(share, interval, expected):
    assert heat.verdict(share, interval) == expected


def test_decision_rule_text_matches_the_constants():
    assert f"{heat.CONFIDENCE:.0%}" == "95%"
    assert heat.CONFIDENCE == 0.95 and heat.MIN_NONZERO_SHARE == 0.5
    assert "entirely above" in heat.DECISION_RULE and "includes zero" in heat.DECISION_RULE
    assert "half of its years" in heat.DECISION_RULE


def test_nonzero_share_skips_nulls():
    assert heat.nonzero_share([0, 0, 3, None, 1]) == 0.5
    assert heat.nonzero_share([None]) == 0.0


def test_no_claim_of_a_rule_stated_before_the_results():
    text = Path(heat.__file__).read_text(encoding="utf-8").lower()
    assert "before any result" not in text and "fixed before" not in text


# --- Sen's interval, which treats the years as independent --------------------------------------


def _by_hand(xs, ys, z):
    """Gilbert's recipe written out directly: sorted slopes, ranks (N-C)/2 and (N+C)/2+1."""
    n = len(xs)
    slopes = sorted((ys[j] - ys[i]) / (xs[j] - xs[i]) for i in range(n) for j in range(i + 1, n))
    counts = {}
    for y in ys:
        counts[y] = counts.get(y, 0) + 1
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in counts.values())) / 18
    c = z * math.sqrt(var)

    def at(rank):
        pos = min(max(rank - 1, 0), len(slopes) - 1)
        lo = math.floor(pos)
        hi = min(lo + 1, len(slopes) - 1)
        return slopes[lo] + (slopes[hi] - slopes[lo]) * (pos - lo)

    return at((len(slopes) - c) / 2), at((len(slopes) + c) / 2 + 1)


def test_sen_interval_of_an_exact_line_is_that_slope():
    xs = [float(i) for i in range(10)]
    assert heat.sen_interval(xs, [2 * x + 1 for x in xs]) == (2.0, 2.0)
    assert heat.sen_interval(xs, [5.0] * 10) == (0.0, 0.0)


def test_sen_interval_clamps_to_the_extreme_slopes_for_tiny_series():
    # Three points, slopes 1, 1.5 and 2: C exceeds N, so both ranks run off the ends.
    assert heat.sen_interval([0.0, 1.0, 2.0], [0.0, 1.0, 3.0]) == (1.0, 2.0)
    # Five points: N = 10 slopes from -1 to 2, and C = 8.0 leaves ranks 1 and 10 (hand-worked).
    assert heat.sen_interval([1.0, 2.0, 3.0, 4.0, 5.0], [1.0, 2.0, 4.0, 3.0, 5.0]) == (-1.0, 2.0)


def test_sen_interval_matches_a_hand_written_recipe_with_ties_and_interpolation():
    xs = [float(i) for i in range(20)]
    ys = [3.0, 3, 4, 6, 5, 7, 7, 9, 8, 10, 12, 11, 11, 13, 15, 14, 16, 16, 18, 17]
    z = 1.959964
    want = _by_hand(xs, ys, z)
    got = heat.sen_interval(xs, ys)
    assert got == pytest.approx(want, abs=1e-4)
    slope = heat.theil_sen(xs, ys)[0]
    assert got[0] < slope < got[1] and got[0] > 0  # a clear rise


def test_sen_interval_flips_with_the_series_and_skips_nulls():
    xs = [float(y) for y in heat.YEARS]
    ys = _noisy(slope=0.4)
    lo, hi = heat.sen_interval(xs, ys)
    flo, fhi = heat.sen_interval(xs, [-y for y in ys])
    assert (flo, fhi) == pytest.approx((-hi, -lo))
    with_gap = [*ys[:10], None, *ys[11:]]
    assert heat.sen_interval(xs, with_gap) is not None
    assert heat.sen_interval([1.0], [1.0]) is None


def test_sen_interval_narrows_with_more_years():
    short = _noisy(n=12, seed=3)
    long = _noisy(n=46, seed=3)
    w_short = heat.sen_interval([float(i) for i in range(12)], short)
    w_long = heat.sen_interval([float(i) for i in range(46)], long)
    assert w_long[1] - w_long[0] < w_short[1] - w_short[0]


def test_lag1_autocorr_of_detrended_counts():
    years = list(range(1980, 2000))
    alternating = [10.0 + (3 if i % 2 else -3) for i in range(20)]
    fit = heat.theil_sen([float(y) for y in years], alternating)
    assert heat.lag1_autocorr(years, alternating, fit) < -0.8
    # a pure trend leaves nothing to correlate: no variation in the residuals
    line = [2.0 * i for i in range(20)]
    assert heat.lag1_autocorr(years, line, heat.theil_sen([float(y) for y in years], line)) is None
    assert heat.lag1_autocorr(years, alternating, None) is None
    smooth = [float(i % 10) for i in range(20)]  # slow sawtooth: neighbours alike
    fit = heat.theil_sen([float(y) for y in years], smooth)
    assert heat.lag1_autocorr(years, smooth, fit) > 0.5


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
    monkeypatch.setattr(common, "load_sources", lambda story_id, *a, **k: _sources(raw_dir))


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


def test_sparse_series_are_not_tested(patched):
    doc = heat.build(resamples=10)
    n_sparse = 0
    for t in heat.THRESHOLDS:
        for city in heat.CITIES:
            counts = [n for _, n in doc["series"][f"{city}_{t}"]["values"]]
            # a near-flat series (every day hot, only leap years differ) has a degenerate interval
            sparse = (
                heat.nonzero_share(counts) < heat.MIN_NONZERO_SHARE
                or max(counts) - min(counts) <= 2
            )
            n_sparse += sparse
            assert (doc["facts"][f"{city}_{t}_verdict"]["value"] == "too sparse") == sparse
            for key in ("ci", "slope", "p", "sen_ci"):
                f = doc["facts"][f"{city}_{t}_{key}"]
                assert (f["display"] == "n/a" and f["value"] is None) == sparse
            assert (f"{city}_{t}_trend" in doc["series"]) != sparse
    assert n_sparse >= 1 and doc["facts"]["n_sparse"]["value"] == n_sparse


def test_build_binds_the_method_constants_and_the_grid_cells(patched):
    f = heat.build(resamples=10)["facts"]
    assert f["resamples"]["display"] == "10"  # whatever the build used
    assert f["block_years"]["display"] == str(heat.BLOCK_YEARS)
    assert f["max_missing"]["display"] == str(heat.MAX_MISSING_DAYS)
    assert f["min_nonzero_share"]["display"] == "50%"
    assert f["first_year"]["display"] == "1980" and f["last_year"]["display"] == "2025"
    assert f["n_years"]["display"] == "46" and f["sen_z"]["display"] == "1.96"
    assert f["delhi_point"]["display"] == "28.6139, 77.2090"
    assert f["delhi_cell"]["display"] == "28.6, 77.2" and f["delhi_elev"]["display"] == "200 m"


def test_build_refuses_a_raw_file_that_differs_from_the_recorded_hash(
    raw_dir, tmp_path, monkeypatch
):
    for city in heat.CITIES:
        shutil.copy(raw_dir / f"{city}.json", tmp_path / f"{city}.json")
    recorded = _sources(tmp_path)
    monkeypatch.setattr(heat, "raw_path", lambda city: tmp_path / f"{city}.json")
    monkeypatch.setattr(common, "load_sources", lambda story_id, *a, **k: recorded)
    heat.build(resamples=5)  # untouched files pass
    path = tmp_path / "mumbai.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(
        common.ContractError, match=r"mumbai\.json differs from the recorded SHA-256"
    ):
        heat.build(resamples=5)
    path.unlink()
    with pytest.raises(common.ContractError, match="missing"):
        heat.build(resamples=5)


def test_build_refuses_when_a_city_has_no_recorded_source(raw_dir, monkeypatch):
    monkeypatch.setattr(heat, "raw_path", lambda city: raw_dir / f"{city}.json")
    monkeypatch.setattr(common, "load_sources", lambda story_id, *a, **k: _sources(raw_dir)[:-1])
    with pytest.raises(common.ContractError, match="nagpur"):
        heat.build(resamples=5)


def test_year_with_missing_days_becomes_null_in_the_series(raw_dir, tmp_path, monkeypatch):
    for city in heat.CITIES:
        doc = json.loads((raw_dir / f"{city}.json").read_text(encoding="utf-8"))
        if city == "delhi":
            vals = doc["daily"][heat.DAILY_VARIABLE]
            for i in range(11):  # 11 null days at the start of 1980
                vals[i] = None
        (tmp_path / f"{city}.json").write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(heat, "raw_path", lambda city: tmp_path / f"{city}.json")
    monkeypatch.setattr(common, "load_sources", lambda story_id, *a, **k: _sources(tmp_path))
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


@pytest.mark.skipif(not PAGE.exists(), reason="page not written yet")
def test_page_carries_the_modified_data_notice_with_the_year_of_retrieval():
    html = PAGE.read_text(encoding="utf-8")
    year = json.loads(DATA.read_text(encoding="utf-8"))["sources"][0]["retrieved"][:4]
    assert re.search(
        r"Contains modified Copernicus Climate Change Service information\s+"
        rf"<span data-ref>{year}</span>",
        html,
    )
    assert "Neither the European Commission nor ECMWF is responsible" in html
    assert "10.24381/cds.e2161bac" in html


@pytest.mark.skipif(not PAGE.exists(), reason="page not written yet")
def test_page_states_the_rule_honestly():
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", PAGE.read_text(encoding="utf-8")))
    assert "not independently pre-registered" in text
    for banned in ("before any result", "was fixed before", "no rise anywhere", "shows no rise"):
        assert banned not in text.lower()
    assert "yearly counts are autocorrelated" not in text
    assert "finds no rise either" not in text
    assert "No clear change is absence of evidence" in text


# --- claims: the direction and ranking words in the prose hold in the committed data -----------


def _values(real):
    return {k: f["value"] for k, f in real["facts"].items()}


@pytest.fixture(scope="module")
def real():
    return json.loads(DATA.read_text(encoding="utf-8"))


@pytest.mark.skipif(not DATA.exists(), reason="public/data/heat.json not built yet")
class TestClaims:
    def test_no_series_rises_under_either_interval(self, real):
        v = _values(real)
        assert v["n_rise"] == 0 and v["sen_n_rise"] == 0
        assert v["rise_series"] == [] and v["sen_rise_series"] == []
        for t in heat.THRESHOLDS:
            for c in heat.CITIES:
                assert v[f"{c}_{t}_verdict"] != "rise" and v[f"{c}_{t}_sen_verdict"] != "rise"

    def test_falls_one_to_four_and_only_delhi_40_under_both(self, real):
        v = _values(real)
        assert v["n_fall"] == 1 <= v["sen_n_fall"] == 4
        assert v["fall_series"] == ["Delhi ≥40 °C"] == v["fall_both_series"]
        assert set(v["fall_series"]) <= set(v["sen_fall_series"])
        assert v["n_fall_both"] == 1
        assert v["n_rise"] + v["n_fall"] + v["n_none"] + v["n_sparse"] == v["n_series"]
        assert v["sen_n_rise"] + v["sen_n_fall"] + v["sen_n_none"] == v["n_tested"]

    def test_delhi_calls_and_directions(self, real):
        v = _values(real)
        assert v["delhi_40_verdict"] == "fall" and v["delhi_40_ci"][1] < 0  # "wholly below zero"
        assert v["delhi_40_slope"] < 0 and v["delhi_40_early"] > v["delhi_40_late"]
        assert v["delhi_35_verdict"] == "no clear change"
        assert v["delhi_35_ci"][0] < 0 < v["delhi_35_ci"][1]  # "includes zero"
        assert v["delhi_40_max"] > 2 * v["delhi_40_min"]  # "swings hard"

    def test_some_series_drift_up_without_clearing_the_bar(self, real):
        v = _values(real)
        assert v["n_late_higher"] >= 1
        for name in v["late_higher_series"]:
            assert name not in v["rise_series"] + v["sen_rise_series"] + v["fall_series"]

    def test_mumbai_35_is_the_closest_to_a_rise(self, real):
        v = _values(real)
        tested = [
            (c, t)
            for t in heat.THRESHOLDS
            for c in heat.CITIES
            if v[f"{c}_{t}_verdict"] != "too sparse"
        ]
        lows = {k: v[f"{k[0]}_{k[1]}_sen_ci"][0] for k in tested}
        assert max(lows, key=lows.get) == ("mumbai", 35)
        assert -0.001 <= lows[("mumbai", 35)] <= 0.0  # touches zero, does not clear it

    def test_sparse_rule_and_the_four_it_removes(self, real):
        v = _values(real)
        assert v["min_nonzero_share"] == heat.MIN_NONZERO_SHARE
        flagged = []
        for t in heat.THRESHOLDS:
            for c in heat.CITIES:
                counts = [n for _, n in real["series"][f"{c}_{t}"]["values"]]
                sparse = heat.nonzero_share(counts) < heat.MIN_NONZERO_SHARE
                assert (v[f"{c}_{t}_verdict"] == "too sparse") == sparse
                if sparse:
                    flagged.append(f"{heat.CITIES[c][0]} ≥{t} °C")
        assert flagged == v["sparse_series"] and len(flagged) == v["n_sparse"] == 4
        assert v["n_tested"] == 12 and v["n_none"] == 11

    def test_autocorrelation_is_small_and_multiple_testing_numbers_agree(self, real):
        v = _values(real)
        assert -0.3 < v["ac_min"] <= v["ac_max"] < 0.3  # "turned out small"
        assert v["chance_any"] == pytest.approx(1 - 0.95 ** v["n_tested"], abs=1e-3)
        assert v["chance_expected"] == pytest.approx(0.05 * v["n_tested"], abs=1e-3)
        assert v["resamples"] == heat.BOOTSTRAP_RESAMPLES and v["sen_z"] == 1.96

    def test_mann_kendall_flags_lean_down_not_up(self, real):
        v = _values(real)
        assert v["n_mk_flagged"] > 0 and v["n_mk_up"] == 0
        edge = [
            1
            for t in heat.THRESHOLDS
            for c in heat.CITIES
            if v[f"{c}_{t}_verdict"] == "no clear change"
            and v[f"{c}_{t}_ci"][0] < 0
            and v[f"{c}_{t}_ci"][1] == 0
        ]
        assert len(edge) == v["n_edge"]

    def test_peak_months(self, real):
        v = _values(real)
        assert v["delhi_40_peak_month"] == 5 and v["delhi_35_peak_month"] == 5  # "also May"
        assert v["mumbai_35_peak_month"] < v["delhi_35_peak_month"]  # "the coast peaks earlier"
        assert v["delhi_35_aprjun_share"] > 0.5 > v["delhi_35_julyoct_share"]

    def test_who_reaches_forty(self, real):
        v = _values(real)
        assert v["zero_40_cities"] == ["Mumbai", "Bengaluru"]
        big = min(v["nagpur_40_mean"], v["ahmedabad_40_mean"])
        assert big > 2 * v["hyderabad_40_mean"] > 0  # "in Delhi's league"
        assert v["hyderabad_40_mean"] > max(v["kolkata_40_mean"], v["chennai_40_mean"])
        assert max(v["kolkata_40_mean"], v["chennai_40_mean"]) < 2  # "barely touch the line"
        assert v["max_35_city"] == "Ahmedabad" and v["min_35_city"] == "Bengaluru"

    def test_season_leaders_and_the_near_tie(self, real):
        v = _values(real)
        assert v["pre_monsoon_first"] == "Nagpur" and v["pre_monsoon_second"] == "Ahmedabad"
        pre_gap = v["pre_monsoon_first_c"] - v["pre_monsoon_second_c"]
        assert pre_gap > 2 * v["narrow_gap"]  # "the only clear call"
        assert 0 < v["narrow_gap"] < 0.5  # "near ties"
        for sk in ("monsoon", "post_monsoon", "winter"):
            gap = v[f"{sk}_first_c"] - v[f"{sk}_second_c"]
            assert 0 <= gap <= v["narrow_gap"] + 1e-6
        assert v["monsoon_first"] == "Delhi" and v["n_near_tie"] == 3 and v["n_seasons"] == 4


# --- the story script: domains cover the data, and nothing throws on a missing series ----------

NODE_CHECK = """
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [js, dataPath] = process.argv.slice(2);
const make = (await import(pathToFileURL(js).href)).default;
const data = JSON.parse(readFileSync(dataPath, "utf8"));
const out = { fit: [], broken: [] };
const states = make(data);
out.n = states.length;
for (const s of states) {
  const vals = s.series.flatMap((x) => x.values.map((p) => p[1])).filter((v) => v != null);
  const ann = (s.annotations ?? []).map((a) => a.y);
  const [lo, hi] = s.y.domain;
  out.fit.push({ lo, hi, max: Math.max(...vals, ...ann), min: Math.min(...vals) });
}
const noTrends = (d) => {
  for (const k of Object.keys(d.series)) if (k.endsWith("_trend")) delete d.series[k];
};
for (const mutate of [
  (d) => { delete d.series.chennai_35_trend; },
  (d) => { delete d.series.delhi_40_trend; delete d.series.delhi_35_trend; },
  (d) => { noTrends(d); delete d.facts.zero_40_cities; delete d.facts.delhi_40_max; },
]) {
  const d = structuredClone(data);
  mutate(d);
  try { out.broken.push(make(d).length); } catch (e) { out.broken.push(String(e)); }
}
try {
  out.noFacts = make({ series: data.series, facts: {} }).length;
} catch (e) {
  out.noFacts = String(e);
}
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def node_report(tmp_path_factory):
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    script = tmp_path_factory.mktemp("nodecheck") / "check.mjs"
    script.write_text(NODE_CHECK, encoding="utf-8")
    done = subprocess.run(
        ["node", str(script), str(JS), str(DATA)],
        capture_output=True,
        text=True,
        timeout=60,
        stdin=subprocess.DEVNULL,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(not (DATA.exists() and JS.exists()), reason="story not built yet")
def test_every_step_y_domain_covers_the_data_with_headroom(node_report):
    for i, fit in enumerate(node_report["fit"]):
        assert fit["lo"] <= fit["min"], f"step {i + 1}: data below the domain"
        assert fit["hi"] > fit["max"], f"step {i + 1}: data max {fit['max']} not under {fit['hi']}"
        assert fit["hi"] >= 1.04 * fit["max"], f"step {i + 1}: no headroom over {fit['max']}"


@pytest.mark.skipif(not (DATA.exists() and JS.exists()), reason="story not built yet")
def test_story_script_gives_one_state_per_step_and_survives_missing_series(node_report):
    html = PAGE.read_text(encoding="utf-8")
    assert node_report["n"] == html.count('<section class="step"') == 10
    assert node_report["broken"] == [10, 10, 10]
    assert node_report["noFacts"] == 10


@pytest.mark.skipif(not JS.exists(), reason="story script not written yet")
def test_story_script_stays_small():
    assert JS.stat().st_size <= 4500  # per-file guard; the site total is the registered budget
