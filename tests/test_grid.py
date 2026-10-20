"""The grid story: filtering, aggregation, share maths, facts, and byte-identical builds.

The fixture is synthetic but in Ember's real long-format layout: India for 2024-01 to 2026-03
with round numbers (so every expected value below can be checked by hand), plus China rows,
a percentage row, an emissions row and a demand row that the filter must ignore.
"""

import json
import re
import shutil
from pathlib import Path

import polars as pl
import pytest

from storydata import common
from storydata.stories import grid

FIXTURE = Path(__file__).parent / "fixtures" / "grid_long.csv"
SOURCES = [
    {
        "name": "Ember monthly electricity data",
        "url": "https://example.test/ember",
        "licence": "CC BY 4.0",
        "licence_url": "https://example.test/licence",
        "retrieved": "2026-10-20",
        "sha256": "0" * 64,
        "bytes": 1,
    }
]
SOURCE_FILE = common.SOURCES_DIR / "grid.json"
RAW = common.RAW_DIR / "grid" / grid.RAW_NAME


@pytest.fixture(scope="module")
def long() -> pl.DataFrame:
    return grid.read_india(FIXTURE)


@pytest.fixture(scope="module")
def wide(long) -> pl.DataFrame:
    return grid.wide_from_long(long)


@pytest.fixture(scope="module")
def doc(wide) -> dict:
    return grid.build_doc(wide, SOURCES)


def test_read_india_keeps_only_india_generation_in_twh(long):
    assert set(long["Variable"]) == set(grid.VARIABLES)
    assert long.height == 10 * 27  # ten variables x 27 months; no China, %, emissions, demand
    assert long["Value"].dtype == pl.String  # raw read is untyped; wide_from_long casts


def test_wide_has_one_sorted_row_per_month(wide):
    months = wide["month"].to_list()
    assert months[0] == "2024-01" and months[-1] == "2026-03"
    assert months == sorted(months) and len(months) == len(set(months)) == 27
    assert wide.columns == ["month", *grid.SERIES]


def test_gas_and_clean_aggregate_the_right_columns(wide):
    jan24 = wide.filter(pl.col("month") == "2024-01").row(0, named=True)
    assert jan24["gas"] == 3  # Gas 2 + Other Fossil 1
    assert jan24["clean"] == 10 + 5 + 8 + 4 + 2 + 1  # solar wind hydro nuclear bio other renewables
    assert jan24["coal"] + jan24["gas"] + jan24["clean"] == jan24["total"] == 133


def test_wide_refuses_gaps_and_missing_variables(long):
    with pytest.raises(ValueError, match="missing variables"):
        grid.wide_from_long(long.filter(pl.col("Variable") != "Wind"))
    gappy = long.with_columns(
        pl.when((pl.col("Variable") == "Coal") & (pl.col("Date") == "2025-03-01"))
        .then(None)
        .otherwise(pl.col("Value"))
        .alias("Value")
    )
    with pytest.raises(ValueError, match="gaps"):
        grid.wide_from_long(gappy)


def test_totals_must_add_up(wide):
    broken = wide.with_columns(pl.when(pl.col("month") == "2025-05").then(500.0)
                               .otherwise(pl.col("total")).alias("total"))  # fmt: skip
    with pytest.raises(ValueError, match="2025-05"):
        grid.compute_facts(broken)


def test_years_and_data_end(doc):
    f = doc["facts"]
    assert (f["year_base"]["display"], f["year_last"]["display"]) == ("2024", "2025")
    assert f["data_end"]["display"] == "March 2026" and f["data_end"]["value"] == "2026-03"


def test_annual_totals_and_growth(doc):
    f = doc["facts"]
    assert f["total_base_twh"]["value"] == 1596  # 133 x 12
    assert f["total_last_twh"]["value"] == 1620  # 134 x 12 + 16 (July hydro/wind) - 4 (Jan hydro)
    assert f["total_growth_pct"]["display"] == "1.5%"
    assert f["total_add_twh"]["display"] == "24"


def test_solar_facts(doc):
    f = doc["facts"]
    assert (f["solar_base_twh"]["display"], f["solar_last_twh"]["display"]) == ("120", "240")
    assert f["solar_mult"]["display"] == "2.0x"
    assert f["solar_add_twh"]["display"] == "120"
    assert f["solar_share_base"]["display"] == "7.5%"  # 120 / 1596
    assert f["solar_share_last"]["display"] == "14.8%"  # 240 / 1620
    assert f["solar_of_growth"]["display"] == "500.0%"  # solar added 5x the net growth
    assert f["solar_record_twh"]["display"] == "25.0"
    assert f["solar_record_month"]["value"] == "2026-03"  # ties go to the latest month


def test_coal_facts_are_unsigned_in_display_and_signed_in_value(doc):
    f = doc["facts"]
    assert f["coal_base_twh"]["display"] == "1,200" and f["coal_last_twh"]["display"] == "1,080"
    assert f["coal_change_pct"]["display"] == "10.0%" and f["coal_change_pct"]["value"] < 0
    assert f["coal_add_twh"]["display"] == "120" and f["coal_add_twh"]["value"] == -120
    assert f["coal_yoy_pct"]["value"] == f["coal_change_pct"]["value"]  # prev year == base here
    assert f["coal_share_base"]["display"] == "75.2%"  # 1200 / 1596
    assert f["coal_share_last"]["display"] == "66.7%"  # 1080 / 1620
    assert f["clean_share_last"]["display"] == "31.1%"  # (41 x 12 + 12) / 1620


def test_coal_dip_years_lists_the_complete_years_coal_fell(doc, wide):
    f = doc["facts"]["coal_dip_years"]
    assert f["value"] == [2025] and f["display"] == "2025"  # 1,200 -> 1,080 TWh
    rising = wide.with_columns(
        pl.when(pl.col("month") >= "2025-01").then(pl.col("coal") + 20).otherwise(pl.col("coal"))
        .alias("coal"), pl.when(pl.col("month") >= "2025-01").then(pl.col("total") + 20)
        .otherwise(pl.col("total")).alias("total"),
    )  # fmt: skip
    assert grid.compute_facts(rising)["coal_dip_years"]["display"] == "none"
    assert grid._join_and(["2020", "2022", "2025"]) == "2020, 2022 and 2025"
    assert grid._join_and(["2020", "2025"]) == "2020 and 2025"


def _shown(display: str) -> float:
    return float(display.replace(",", "").rstrip("%"))


def test_added_twh_is_the_difference_of_the_numbers_the_page_shows(wide):
    """Rounding each total first would make 241 - 120 = 121 while the exact gap rounds to 120."""
    bump = {"2024-01": 0.4, "2025-01": 0.6}  # fractions that round the wrong way
    cols = ("coal", "solar", "clean", "total")
    mult = {"coal": 1, "solar": 1, "clean": 1, "total": 2}

    def shift(c: str) -> pl.Expr:
        e = pl.col(c)
        for m, d in bump.items():
            e = pl.when(pl.col("month") == m).then(pl.col(c) + d * mult[c]).otherwise(e)
        return e.alias(c)

    f = grid.compute_facts(wide.with_columns(*(shift(c) for c in cols)))
    d = {k: v["display"] for k, v in f.items()}
    for name in ("total", "solar", "coal"):
        base, last = _shown(d[f"{name}_base_twh"]), _shown(d[f"{name}_last_twh"])
        assert abs(last - base) == _shown(d[f"{name}_add_twh"]), name
    # ... and the exact differences would not have matched, so the test is not vacuous
    assert round(f["solar_last_twh"]["value"] - f["solar_base_twh"]["value"]) != _shown(
        d["solar_last_twh"]
    ) - _shown(d["solar_base_twh"])
    assert f["solar_of_growth"]["value"] == pytest.approx(
        _shown(d["solar_add_twh"]) / _shown(d["total_add_twh"]), abs=1e-6
    )
    assert f["coal_of_growth"]["value"] == pytest.approx(
        -_shown(d["coal_add_twh"]) / _shown(d["total_add_twh"]), abs=1e-6
    )


def test_year_to_date_compares_the_same_months(doc):
    f = doc["facts"]
    assert f["ytd_label"]["display"] == "January to March"
    assert f["ytd_coal_pct"]["display"] == "11.1%"  # 300 / 270
    assert f["ytd_total_pct"]["display"] == "12.3%"  # 447 / 398
    assert f["ytd_solar_add_twh"]["display"] == "15"  # 75 - 60


def test_seasonal_facts(doc):
    f = doc["facts"]
    assert f["hydro_peak_twh"]["display"] == "20.0" and f["hydro_peak_month"]["value"] == "2025-07"
    assert f["hydro_low_twh"]["display"] == "4.0" and f["hydro_low_month"]["value"] == "2025-01"
    assert f["wind_peak_month"]["display"] == "July 2025"
    assert f["wind_low_twh"]["display"] == "6.0"
    assert f["clean_share_monsoon"]["value"] > f["clean_share_rest"]["value"]
    assert f["coal_share_monsoon"]["value"] < f["coal_share_rest"]["value"]


def test_share_maths_match_a_direct_computation(wide, doc):
    rows = wide.filter(pl.col("month").str.starts_with("2025")).to_dicts()
    clean, total = sum(r["clean"] for r in rows), sum(r["total"] for r in rows)
    assert doc["facts"]["clean_share_last"]["value"] == pytest.approx(clean / total, abs=1e-6)


def test_every_fact_has_value_display_and_what(doc):
    for key, f in doc["facts"].items():
        assert set(f) == {"value", "display", "what"}, key
        assert f["display"].strip() and f["what"].strip(), key


def test_clean_series_label_does_not_leave_out_other_renewables(doc):
    label = doc["series"]["clean"]["label"]
    assert "bio" not in label and "wind" not in label  # a list would be incomplete
    assert label == "Clean (non-fossil)"


def test_document_passes_the_contract(doc):
    common.validate_story(doc)
    assert doc["id"] == "grid" and doc["x"] == "month"
    assert list(doc["series"]) == list(grid.SERIES)


def _bytes(doc: dict, out_dir: Path) -> bytes:
    return common.write_story(doc, out_dir).read_bytes()


def test_build_is_byte_identical_and_independent_of_row_order(long, tmp_path):
    first = _bytes(grid.build_doc(grid.wide_from_long(long), SOURCES), tmp_path / "a")
    second = _bytes(grid.build_doc(grid.wide_from_long(long), SOURCES), tmp_path / "b")
    shuffled = long.sample(fraction=1.0, shuffle=True, seed=7)
    third = _bytes(grid.build_doc(grid.wide_from_long(shuffled), SOURCES), tmp_path / "c")
    reversed_ = _bytes(grid.build_doc(grid.wide_from_long(long.reverse()), SOURCES), tmp_path / "d")
    assert first == second == third == reversed_


def test_build_and_fetch_use_the_patched_paths(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    (raw_dir / "grid").mkdir(parents=True)
    shutil.copy(FIXTURE, raw_dir / "grid" / grid.RAW_NAME)
    monkeypatch.setattr(common, "RAW_DIR", raw_dir)
    recorded = [{**SOURCES[0], "sha256": common.sha256_file(FIXTURE)}]
    monkeypatch.setattr(common, "load_sources", lambda story_id: recorded)
    built = grid.build()
    common.validate_story(built)
    assert built["facts"]["year_last"]["display"] == "2025"

    def fake_download(url, dest, **_):
        assert url == grid.CSV_URL
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURE, dest)
        return dest

    monkeypatch.setattr(common, "download", fake_download)
    (src,) = grid.fetch()
    assert src.licence == "CC BY 4.0" and src.licence_url == grid.LICENCE_URL
    assert src.url == grid.CSV_URL and src.bytes == FIXTURE.stat().st_size  # the file itself
    assert src.sha256 == common.sha256_file(FIXTURE)


def test_build_refuses_a_raw_file_that_is_not_the_recorded_download(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    (raw_dir / "grid").mkdir(parents=True)
    shutil.copy(FIXTURE, raw_dir / "grid" / grid.RAW_NAME)
    monkeypatch.setattr(common, "RAW_DIR", raw_dir)
    monkeypatch.setattr(common, "load_sources", lambda story_id: SOURCES)  # sha256 is all zeros
    with pytest.raises(common.ContractError, match="SHA-256"):
        grid.build()


@pytest.mark.skipif(not SOURCE_FILE.exists(), reason="data/sources/grid.json not recorded yet")
def test_recorded_source_is_the_downloaded_csv_and_matches_the_raw_file():
    (src,) = json.loads(SOURCE_FILE.read_text(encoding="utf-8"))
    assert src["url"] == grid.CSV_URL
    assert src["licence"] == "CC BY 4.0" and src["licence_url"] == grid.LICENCE_URL
    if RAW.exists():
        assert common.sha256_file(RAW) == src["sha256"] and RAW.stat().st_size == src["bytes"]


# --- the claims the page makes in words ------------------------------------------------------
# The prose says "rose" or "fell" in plain words. These checks tie those words to the data, and
# run on the committed JSON once it exists, so a data refresh that reverses a claim fails here.

DATA = common.DATA_OUT_DIR / "grid.json"


@pytest.mark.skipif(not DATA.exists(), reason="public/data/grid.json not built yet")
def test_directional_claims_in_the_prose_hold_in_the_real_data():
    facts = json.loads(DATA.read_text(encoding="utf-8"))["facts"]
    v = {k: f["value"] for k, f in facts.items()}
    assert v["total_growth_pct"] > 0 and v["solar_mult"] > 1
    assert v["coal_add_twh"] > 0 and v["coal_change_pct"] > 0  # coal rose over the period
    assert v["coal_add_twh"] > v["solar_add_twh"]  # coal added more than solar did
    assert v["coal_yoy_pct"] < 0  # ... but fell in the last complete year
    dips = v["coal_dip_years"]  # "with dips in ...": at least one, and the last year is one
    assert (
        dips and v["year_last"] in dips and all(v["year_base"] < y <= v["year_last"] for y in dips)
    )
    assert v["coal_share_last"] < v["coal_share_base"]
    assert v["clean_share_last"] > v["clean_share_base"]
    assert v["ytd_coal_pct"] > 0 and v["ytd_total_pct"] > v["ytd_coal_pct"]
    assert v["clean_share_monsoon"] > v["clean_share_rest"]
    assert v["coal_share_monsoon"] < v["coal_share_rest"]
    assert v["hydro_peak_twh"] > v["hydro_low_twh"] and v["wind_peak_twh"] > v["wind_low_twh"]
    assert v["solar_record_month"] == v["data_end"]  # "the latest month is the record"


def test_retrieval_date_comes_from_the_recorded_source(doc):
    assert doc["facts"]["retrieved"]["display"] == "20 October 2026"


# --- the page -------------------------------------------------------------------------------

PAGE = common.PUBLIC_DIR / "grid.html"


@pytest.mark.skipif(not PAGE.exists(), reason="public/grid.html not written yet")
def test_page_has_focusable_steps_and_a_noscript_with_bound_facts():
    html = PAGE.read_text(encoding="utf-8")
    steps = re.findall(r'<section class="step"([^>]*)>', html)
    assert len(steps) >= 6
    assert all('tabindex="0"' in attrs for attrs in steps)
    noscript = re.search(r"<noscript>(.*?)</noscript>", html, re.S)
    assert noscript, "missing <noscript>"
    assert 'href="data/grid.json"' in noscript.group(1)
    assert len(re.findall(r'data-fact="grid\.\w+"', noscript.group(1))) >= 8
    assert 'href="index.html"' in html and 'data-story="grid"' in html


@pytest.mark.skipif(not PAGE.exists(), reason="public/grid.html not written yet")
def test_footer_links_the_dataset_page_and_the_csv_that_was_downloaded():
    foot = PAGE.read_text(encoding="utf-8").split("<footer", 1)[1]
    assert f'href="{grid.DATASET_URL}"' in foot and f'href="{grid.CSV_URL}"' in foot
    assert f'href="{grid.LICENCE_URL}"' in foot


@pytest.mark.skipif(not (PAGE.exists() and DATA.exists()), reason="page or data not built yet")
def test_page_shows_added_twh_that_subtract_cleanly():
    html = PAGE.read_text(encoding="utf-8")
    facts = json.loads(DATA.read_text(encoding="utf-8"))["facts"]

    def shown(key: str) -> int:
        return int(facts[key]["display"].replace(",", ""))

    for name in ("total", "solar", "coal"):
        assert abs(shown(f"{name}_last_twh") - shown(f"{name}_base_twh")) == shown(
            f"{name}_add_twh"
        )
        if name != "total":  # the page prints the solar and coal figures
            assert f'data-fact="grid.{name}_add_twh">{facts[f"{name}_add_twh"]["display"]}<' in html
    assert "Coal did not fall" not in html  # it fell in two of the years; the heading says so
