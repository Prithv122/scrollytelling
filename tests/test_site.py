"""The real site: prose numbers match the data, and the size budgets hold."""

import gzip
from pathlib import Path

from storydata.check import check_site
from storydata.common import MAX_STORY_BYTES, PUBLIC_DIR

MAX_JS_BYTES = 40_000
MAX_JS_GZIP_BYTES = 20_000


def test_every_prose_number_matches_the_data():
    problems = check_site()
    assert problems == [], "\n".join(map(str, problems))


def test_story_json_budget():
    for p in (PUBLIC_DIR / "data").glob("*.json"):
        assert p.stat().st_size <= MAX_STORY_BYTES, p.name


def test_js_budget():
    total = sum(p.stat().st_size for p in Path(PUBLIC_DIR / "js").rglob("*.js"))
    assert total <= MAX_JS_BYTES, f"{total:,} bytes of JS"


def test_js_gzip_budget():
    files = list(Path(PUBLIC_DIR / "js").rglob("*.js"))
    total = sum(len(gzip.compress(p.read_bytes(), compresslevel=9)) for p in files)
    assert total <= MAX_JS_GZIP_BYTES, f"{total:,} bytes of JS, gzipped"
