"""The prose-number check: every number a reader sees in a story comes from the data.

Rules (GUIDELINES.md, non-negotiable 1):

1. Each element with ``data-fact="<story>.<key>"`` must name a fact that exists in
   ``public/data/<story>.json`` and its text must equal that fact's ``display``.
2. Inside a ``.step``, no digit may appear outside a ``data-fact`` element, except four-digit
   years and the fixed terms in ``TERMS_WITH_DIGITS``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from storydata.common import PUBLIC_DIR

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
        "track", "wbr"}  # fmt: skip
TERMS_WITH_DIGITS = ("PM2.5", "PM10", "CO2", "COVID-19")
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}s?\b")
DIGIT_RE = re.compile(r"\d")


@dataclass(frozen=True)
class Problem:
    page: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.page}:{self.line}: {self.message}"


@dataclass
class _Open:
    tag: str
    is_step: bool
    fact: str | None
    line: int
    text: list[str]


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[_Open] = []
        self.facts: list[tuple[str, str, int]] = []  # (fact ref, text, line)
        self.stray: list[tuple[str, int]] = []  # step text outside facts, with line

    def _in_step(self) -> bool:
        return any(o.is_step for o in self.stack)

    def _fact_open(self) -> _Open | None:
        return next((o for o in reversed(self.stack) if o.fact), None)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in VOID:
            return
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        self.stack.append(_Open(tag, "step" in classes, a.get("data-fact"), self.getpos()[0], []))

    def handle_endtag(self, tag: str) -> None:
        # Pop to the matching tag; tolerate implied closes (html-validate polices markup).
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                for o in self.stack[i:][::-1]:
                    if o.fact:
                        self.facts.append((o.fact, "".join(o.text), o.line))
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        f = self._fact_open()
        if f is not None:
            f.text.append(data)
        elif self._in_step() and data.strip():
            self.stray.append((data, self.getpos()[0]))


def _norm(text: str) -> str:
    return " ".join(text.split())


def _strip_allowed(text: str) -> str:
    for term in TERMS_WITH_DIGITS:
        text = text.replace(term, "")
    return YEAR_RE.sub("", text)


def load_facts(data_dir: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in sorted(data_dir.glob("*.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        out[doc["id"]] = doc.get("facts", {})
    return out


def check_page(path: Path, facts: dict[str, dict]) -> list[Problem]:
    parser = _PageParser()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    problems: list[Problem] = []
    for ref, text, line in parser.facts:
        story, _, key = ref.partition(".")
        if story not in facts:
            problems.append(Problem(path.name, line, f"{ref}: no data file for story {story!r}"))
            continue
        if key not in facts[story]:
            problems.append(Problem(path.name, line, f"{ref}: unknown fact"))
            continue
        want = facts[story][key]["display"]
        if _norm(text) != want:
            problems.append(Problem(path.name, line, f"{ref}: page says {_norm(text)!r}, "
                                                     f"data says {want!r}"))  # fmt: skip
    for text, line in parser.stray:
        if DIGIT_RE.search(_strip_allowed(text)):
            problems.append(
                Problem(path.name, line, f"hand-typed number in step text: {_norm(text)[:80]!r}")
            )
    return problems


def check_site(public_dir: Path = PUBLIC_DIR) -> list[Problem]:
    facts = load_facts(public_dir / "data")
    problems: list[Problem] = []
    for page in sorted(public_dir.glob("*.html")):
        problems.extend(check_page(page, facts))
    return problems
