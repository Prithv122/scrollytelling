"""The hub page's cover pictures are drawn from the committed data."""

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COVERS = runpy.run_path(str(ROOT / "scripts" / "draw_covers.py"))["COVERS"]


@pytest.mark.parametrize("story", sorted(COVERS))
def test_cover_matches_the_data(story):
    committed = (ROOT / "public" / "img" / f"cover-{story}.svg").read_text(encoding="utf-8")
    assert committed == COVERS[story]()
