"""Shared pieces of the pipeline: downloads, the story JSON contract, number formatting."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
SOURCES_FILE = ROOT / "data" / "SOURCES.json"
PUBLIC_DIR = ROOT / "public"
DATA_OUT_DIR = PUBLIC_DIR / "data"

MAX_STORY_BYTES = 150_000
X_PATTERNS = {
    "month": re.compile(r"^\d{4}-\d{2}$"),
    "year": re.compile(r"^\d{4}$"),
    "day": re.compile(r"^\d{4}-\d{2}-\d{2}$"),
}
KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
USER_AGENT = "scrollytelling-data-pipeline/0.1 (portfolio project; contact via GitHub)"


class ContractError(ValueError):
    """A story document does not match the data contract in GUIDELINES.md."""


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    licence: str
    licence_url: str
    retrieved: str
    sha256: str
    bytes: int


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, *, timeout: float = 120.0) -> Path:
    """Stream ``url`` to ``dest`` (atomically, via a .part file). Returns ``dest``."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    headers = {"User-Agent": USER_AGENT}
    with (
        httpx.stream("GET", url, headers=headers, timeout=timeout, follow_redirects=True) as r,
        part.open("wb") as f,
    ):
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            f.write(chunk)
    part.replace(dest)
    return dest


def make_source(
    *, name: str, url: str, licence: str, licence_url: str, path: Path, retrieved: str | None = None
) -> Source:
    return Source(
        name=name,
        url=url,
        licence=licence,
        licence_url=licence_url,
        retrieved=retrieved or date.today().isoformat(),
        sha256=sha256_file(path),
        bytes=path.stat().st_size,
    )


def record_sources(story_id: str, sources: list[Source], path: Path = SOURCES_FILE) -> None:
    """Replace this story's entries in ``data/SOURCES.json``, keeping the other stories'."""
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    doc[story_id] = [asdict(s) for s in sources]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_sources(story_id: str, path: Path = SOURCES_FILE) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if story_id not in doc:
        raise ContractError(f"no sources recorded for {story_id!r}; run `storydata fetch` first")
    return doc[story_id]


# --- number formatting: the single place a fact's display text is produced ---------------


def fmt_pct(share: float, digits: int = 1) -> str:
    """0.0912 -> '9.1%'."""
    return f"{share * 100:.{digits}f}%"


def fmt_num(value: float, digits: int = 0) -> str:
    """Thousands separators, fixed decimals: 12345.6 -> '12,346'; (1.234, 1) -> '1.2'."""
    return f"{value:,.{digits}f}"


def fmt_mult(ratio: float, digits: int = 1) -> str:
    """3.04 -> '3.0x'. Uses a plain x so the text survives every font."""
    return f"{ratio:.{digits}f}x"


def fact(value: float | int | str, display: str, what: str) -> dict:
    return {"value": value, "display": display, "what": what}


# --- the contract ------------------------------------------------------------------------


def validate_story(doc: dict) -> None:
    """Raise ContractError unless ``doc`` matches the data contract (GUIDELINES.md)."""
    for field in ("id", "title", "x", "sources", "series", "facts"):
        if field not in doc:
            raise ContractError(f"missing field {field!r}")
    if not KEY_RE.match(doc["id"]):
        raise ContractError(f"bad id {doc['id']!r}")
    x_kind = doc["x"]
    if x_kind not in X_PATTERNS:
        raise ContractError(f"x must be one of {sorted(X_PATTERNS)}, got {x_kind!r}")
    if not doc["sources"]:
        raise ContractError("at least one source is required")
    for s in doc["sources"]:
        for f in ("name", "url", "licence", "licence_url", "retrieved", "sha256", "bytes"):
            if f not in s:
                raise ContractError(f"source missing {f!r}: {s.get('name')}")

    series = doc["series"]
    if not series:
        raise ContractError("at least one series is required")
    grid: list[str] | None = None
    for key, s in series.items():
        if not KEY_RE.match(key):
            raise ContractError(f"bad series key {key!r}")
        for f in ("label", "unit", "values"):
            if f not in s:
                raise ContractError(f"series {key!r} missing {f!r}")
        xs = [pair[0] for pair in s["values"]]
        if any(len(pair) != 2 for pair in s["values"]):
            raise ContractError(f"series {key!r}: every value must be [x, y]")
        if not all(isinstance(x, str) and X_PATTERNS[x_kind].match(x) for x in xs):
            raise ContractError(f"series {key!r}: x values must match {x_kind!r}")
        if xs != sorted(xs) or len(set(xs)) != len(xs):
            raise ContractError(f"series {key!r}: x values must be ascending and unique")
        for _, y in s["values"]:
            if y is not None and not isinstance(y, int | float):
                raise ContractError(f"series {key!r}: y must be a number or null")
        if grid is None:
            grid = xs
        elif xs != grid:
            raise ContractError(f"series {key!r} does not share the x grid of the first series")

    for key, f in doc["facts"].items():
        if not KEY_RE.match(key):
            raise ContractError(f"bad fact key {key!r}")
        for field in ("value", "display", "what"):
            if field not in f:
                raise ContractError(f"fact {key!r} missing {field!r}")
        if not isinstance(f["display"], str) or not f["display"].strip():
            raise ContractError(f"fact {key!r}: display must be non-empty text")


def write_story(doc: dict, out_dir: Path = DATA_OUT_DIR) -> Path:
    """Validate and write ``public/data/<id>.json`` (compact, stable key order)."""
    validate_story(doc)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{doc['id']}.json"
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    if len(text.encode("utf-8")) > MAX_STORY_BYTES:
        raise ContractError(f"{path.name} is over the {MAX_STORY_BYTES:,}-byte budget")
    path.write_text(text + "\n", encoding="utf-8")
    return path
