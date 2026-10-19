import json

import pytest

from storydata.common import (
    ContractError,
    fmt_mult,
    fmt_num,
    fmt_pct,
    validate_story,
    write_story,
)


def _doc(**over):
    doc = {
        "id": "demo",
        "title": "Demo",
        "x": "month",
        "sources": [
            {
                "name": "n",
                "url": "https://example.org",
                "licence": "CC BY 4.0",
                "licence_url": "https://creativecommons.org/licenses/by/4.0/",
                "retrieved": "2026-10-20",
                "sha256": "0" * 64,
                "bytes": 1,
            }
        ],
        "series": {
            "a": {"label": "A", "unit": "TWh", "values": [["2020-01", 1.0], ["2020-02", None]]},
            "b": {"label": "B", "unit": "TWh", "values": [["2020-01", 2], ["2020-02", 3]]},
        },
        "facts": {"a_max": {"value": 1.0, "display": "1.0", "what": "max of a"}},
    }
    doc.update(over)
    return doc


def test_valid_document_passes():
    validate_story(_doc())


@pytest.mark.parametrize(
    "over, msg",
    [
        ({"x": "week"}, "x must be"),
        ({"sources": []}, "at least one source"),
        ({"series": {}}, "at least one series"),
        ({"series": {"Bad": {"label": "", "unit": "", "values": []}}}, "bad series key"),
        (
            {"series": {"a": {"label": "A", "unit": "u", "values": [["2020-1", 1]]}}},
            "must match",
        ),
        (
            {
                "series": {
                    "a": {"label": "A", "unit": "u", "values": [["2020-02", 1], ["2020-01", 1]]}
                }
            },
            "ascending",
        ),
        (
            {
                "series": {
                    "a": {"label": "A", "unit": "u", "values": [["2020-01", 1]]},
                    "b": {"label": "B", "unit": "u", "values": [["2020-02", 1]]},
                }
            },
            "x grid",
        ),
        ({"series": {"a": {"label": "A", "unit": "u", "values": [["2020-01", "1"]]}}}, "number"),
        ({"facts": {"k": {"value": 1, "display": " ", "what": "w"}}}, "display"),
    ],
)
def test_contract_violations(over, msg):
    with pytest.raises(ContractError, match=msg):
        validate_story(_doc(**over))


def test_write_story_round_trips(tmp_path):
    path = write_story(_doc(), tmp_path)
    assert json.loads(path.read_text(encoding="utf-8"))["facts"]["a_max"]["display"] == "1.0"


def test_write_story_enforces_budget(tmp_path):
    big = [[f"{2000 + i // 12}-{i % 12 + 1:02d}", 123456.789] for i in range(300)]
    series = {f"s{i}": {"label": "x" * 200, "unit": "u", "values": big} for i in range(30)}
    with pytest.raises(ContractError, match="budget"):
        write_story(_doc(series=series), tmp_path)


def test_formatters():
    assert fmt_pct(0.0912) == "9.1%"
    assert fmt_num(12345.6) == "12,346"
    assert fmt_num(1.234, 1) == "1.2"
    assert fmt_mult(3.04) == "3.0x"


def test_sources_round_trip(tmp_path):
    from storydata.common import load_sources, make_source, record_sources

    raw = tmp_path / "raw.csv"
    raw.write_bytes(b"a,b\n1,2\n")
    src = make_source(name="n", url="u", licence="l", licence_url="lu", path=raw, retrieved="d")
    record_sources("demo", [src], tmp_path)
    (loaded,) = load_sources("demo", tmp_path)
    assert loaded["bytes"] == 8 and len(loaded["sha256"]) == 64
    with pytest.raises(ContractError, match="no sources"):
        load_sources("other", tmp_path)


def test_write_story_is_byte_deterministic_with_lf(tmp_path):
    a = write_story(_doc(), tmp_path / "a").read_bytes()
    b = write_story(_doc(), tmp_path / "b").read_bytes()
    assert a == b
    assert b"\r\n" not in a and a.endswith(b"\n")
