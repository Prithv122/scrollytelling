import json

from storydata.check import check_site


def _site(tmp_path, body, facts, head=""):
    (tmp_path / "data").mkdir(parents=True)
    (tmp_path / "data" / "demo.json").write_text(
        json.dumps({"id": "demo", "facts": facts}), encoding="utf-8"
    )
    html = f"<html><head>{head}</head><body>{body}</body></html>"
    (tmp_path / "demo.html").write_text(html, encoding="utf-8")
    return tmp_path


FACTS = {
    "share": {"value": 0.091, "display": "9.1%", "what": "share"},
    "year": {"value": 2025, "display": "2025", "what": "last full year"},
}


def _msgs(tmp_path, body, head=""):
    return [p.message for p in check_site(_site(tmp_path, body, FACTS, head))]


def test_bound_facts_pass(tmp_path):
    body = (
        '<section class="step"><p>Solar hit <span data-fact="demo.share">9.1%</span> in '
        '<span data-fact="demo.year">2025</span>.</p></section>'
    )
    assert _msgs(tmp_path, body) == []


def test_wrong_display_is_caught(tmp_path):
    (msg,) = _msgs(tmp_path, '<p><b data-fact="demo.share">9.2%</b></p>')
    assert "page says '9.2%'" in msg


def test_unknown_fact_and_story(tmp_path):
    msgs = _msgs(
        tmp_path, '<p><span data-fact="demo.nope">x</span><i data-fact="other.x">y</i></p>'
    )
    assert any("unknown fact" in m for m in msgs)
    assert any("no data file" in m for m in msgs)


def test_hand_typed_numbers_anywhere_in_the_body_are_caught(tmp_path):
    body = (
        "<header><p>Data to June 2026</p></header>"
        '<section class="step"><p>Coal fell by 12 TWh.</p></section>'
        "<noscript><p>Solar: 9.1%</p></noscript>"
        "<footer><p>Blocks of 5 years</p></footer>"
    )
    assert len([m for m in _msgs(tmp_path, body) if "hand-typed number" in m]) == 4


def test_years_are_not_exempt(tmp_path):
    (msg,) = _msgs(tmp_path, '<section class="step"><p>From 1980 on.</p></section>')
    assert "hand-typed number" in msg


def test_number_words_are_caught(tmp_path):
    (msg,) = _msgs(tmp_path, "<p>All five cities, and twice as many days.</p>")
    assert "number word 'five'" in msg


def test_superscripts_and_fractions_count_as_digits(tmp_path):
    assert _msgs(tmp_path / "a", "<p>About ½ of it</p>")
    assert _msgs(tmp_path / "b", "<p>Area in km²</p>")


def test_terms_refs_and_code_are_allowed(tmp_path):
    body = (
        "<p>PM2.5 in µg/m³, shown monthly.</p>"
        "<footer><p><span data-ref>CC BY 4.0</span>, <cite data-ref>17 U.S.C. 105</cite>, "
        "<code>models=era5_land</code></p></footer>"
    )
    assert _msgs(tmp_path, body) == []


def test_attributes_are_checked(tmp_path):
    (msg,) = _msgs(tmp_path, '<figure aria-label="Solar rose 4.3x"></figure>')
    assert "aria-label" in msg


def test_head_allows_years_only(tmp_path):
    head = '<title>Heat 1980 to 2025</title><meta name="description" content="Up 35.5%">'
    (msg,) = _msgs(tmp_path, "<p>ok</p>", head)
    assert "35.5%" in msg


def test_script_and_style_are_ignored(tmp_path):
    body = "<script>const x = 12;</script><style>p { margin: 2px }</style><p>ok</p>"
    assert _msgs(tmp_path, body) == []
