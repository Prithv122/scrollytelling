import json

from storydata.check import check_page, check_site


def _site(tmp_path, html, facts):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "demo.json").write_text(
        json.dumps({"id": "demo", "facts": facts}), encoding="utf-8"
    )
    (tmp_path / "demo.html").write_text(html, encoding="utf-8")
    return tmp_path


FACTS = {"share": {"value": 0.091, "display": "9.1%", "what": "share"}}


def test_matching_fact_passes(tmp_path):
    html = (
        '<section class="step"><p>Solar hit <span data-fact="demo.share">9.1%</span>'
        " in 2025.</p></section>"
    )
    assert check_site(_site(tmp_path, html, FACTS)) == []


def test_wrong_display_is_caught(tmp_path):
    html = '<section class="step"><p><b data-fact="demo.share">9.2%</b></p></section>'
    (problem,) = check_site(_site(tmp_path, html, FACTS))
    assert "page says '9.2%'" in problem.message


def test_unknown_fact_and_story(tmp_path):
    html = '<p><span data-fact="demo.nope">1</span><span data-fact="other.x">2</span></p>'
    msgs = [p.message for p in check_site(_site(tmp_path, html, FACTS))]
    assert any("unknown fact" in m for m in msgs)
    assert any("no data file" in m for m in msgs)


def test_hand_typed_number_in_step_is_caught(tmp_path):
    html = '<section class="step"><p>Coal fell by 12 TWh in 2024.</p></section>'
    (problem,) = check_site(_site(tmp_path, html, FACTS))
    assert "hand-typed number" in problem.message


def test_years_terms_and_text_outside_steps_are_allowed(tmp_path):
    html = (
        "<header><p>Data to June 2026, CC BY 4.0</p></header>"
        '<section class="step"><p>PM2.5 in the 2010s and 2024<br>was high.</p></section>'
    )
    assert check_site(_site(tmp_path, html, FACTS)) == []


def test_nested_markup_inside_fact_and_whitespace(tmp_path):
    html = (
        '<section class="step"><p><strong data-fact="demo.share">\n  9.1%\n</strong></p></section>'
    )
    site = _site(tmp_path, html, FACTS)
    assert check_page(site / "demo.html", {"demo": FACTS}) == []
