"""The prose-number check: every number a reader sees in a story comes from the data.

Rules (GUIDELINES.md, non-negotiable 1):

1. Each element with ``data-fact="<story>.<key>"`` must name a fact that exists in
   ``public/data/<story>.json`` and its text must equal that fact's ``display``.
2. Anywhere in ``<body>`` (header, steps, ``<noscript>``, footer), no digit and no number word may
   appear outside a ``data-fact`` element, except inside a ``data-ref`` element or ``<code>``:
   those hold citations and identifiers (a licence name, a statute, a DOI, a URL, a query
   parameter), never a measured quantity. Years are not exempt: a year the data decides is a
   fact. The fixed terms in ``TERMS_WITH_DIGITS`` are allowed.
3. The same digit rule applies to the ``aria-label``, ``title`` and ``alt`` attributes in the body.
4. ``<title>`` and the meta description may contain four-digit years and nothing else numeric.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from storydata.common import PUBLIC_DIR

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
        "track", "wbr"}  # fmt: skip
SKIP = {"script", "style"}
CHECKED_ATTRS = ("aria-label", "title", "alt")
TERMS_WITH_DIGITS = ("PM2.5", "PM10", "CO2", "COVID-19", "µg/m³", "m³")
# ASCII digits, superscripts, subscripts and vulgar fractions all count as numbers.
DIGIT_RE = re.compile(r"[0-9²³¹¼-¾⁰-⁹₀-₉⅐-⅟]")
NUMBER_WORD_RE = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
    r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|"
    r"ninety|hundreds?|thousands?|millions?|billions?|dozens?|twice|thrice|double[ds]?|"
    r"tripled?|quadrupled?|halved)\b",
    re.IGNORECASE,
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")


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
    fact: str | None
    exempt: bool  # data-ref or <code>: citations and identifiers
    line: int
    text: list[str] = field(default_factory=list)


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[_Open] = []
        self.facts: list[tuple[str, str, int]] = []  # (fact ref, text, line)
        self.body_text: list[tuple[str, int]] = []  # unbound body text, with line
        self.attr_text: list[tuple[str, str, int]] = []  # (attribute, value, line)
        self.head_text: list[tuple[str, int]] = []  # <title> text and meta description
        self.in_body = False
        self.skip = 0

    def _fact_open(self) -> _Open | None:
        return next((o for o in reversed(self.stack) if o.fact), None)

    def _exempt(self) -> bool:
        return any(o.exempt for o in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        line = self.getpos()[0]
        if tag == "body":
            self.in_body = True
        if tag == "meta" and a.get("name") == "description":
            self.head_text.append((a.get("content", ""), line))
        if self.in_body and not self._exempt():
            for name in CHECKED_ATTRS:
                if a.get(name):
                    self.attr_text.append((name, a[name], line))
        if tag in SKIP:
            self.skip += 1
        if tag in VOID:
            return
        exempt = "data-ref" in a or tag == "code"
        self.stack.append(_Open(tag, a.get("data-fact"), exempt, line))

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        # Pop to the matching tag; tolerate implied closes (html-validate polices markup).
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                for o in self.stack[i:][::-1]:
                    if o.fact:
                        self.facts.append((o.fact, "".join(o.text), o.line))
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        if self.skip or not data.strip():
            return
        line = self.getpos()[0]
        if not self.in_body:
            if any(o.tag == "title" for o in self.stack):
                self.head_text.append((data, line))
            return
        f = self._fact_open()
        if f is not None:
            f.text.append(data)
        elif not self._exempt():
            self.body_text.append((data, line))


def _norm(text: str) -> str:
    return " ".join(text.split())


def _strip_terms(text: str) -> str:
    for term in TERMS_WITH_DIGITS:
        text = text.replace(term, "")
    return text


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
    page = path.name

    for ref, text, line in parser.facts:
        story, _, key = ref.partition(".")
        if story not in facts:
            problems.append(Problem(page, line, f"{ref}: no data file for story {story!r}"))
        elif key not in facts[story]:
            problems.append(Problem(page, line, f"{ref}: unknown fact"))
        elif _norm(text) != facts[story][key]["display"]:
            want = facts[story][key]["display"]
            problems.append(
                Problem(page, line, f"{ref}: page says {_norm(text)!r}, data says {want!r}")
            )

    for text, line in parser.body_text:
        bare = _strip_terms(text)
        if DIGIT_RE.search(bare):
            problems.append(Problem(page, line, f"hand-typed number: {_norm(text)[:80]!r}"))
        elif m := NUMBER_WORD_RE.search(bare):
            problems.append(
                Problem(page, line, f"number word {m.group(0)!r}: {_norm(text)[:80]!r}")
            )

    for name, value, line in parser.attr_text:
        if DIGIT_RE.search(_strip_terms(value)):
            problems.append(Problem(page, line, f"hand-typed number in {name}: {value[:80]!r}"))

    for text, line in parser.head_text:
        if DIGIT_RE.search(YEAR_RE.sub("", _strip_terms(text))):
            problems.append(Problem(page, line, f"number other than a year in head: {text[:80]!r}"))
    return problems


def check_site(public_dir: Path = PUBLIC_DIR) -> list[Problem]:
    facts = load_facts(public_dir / "data")
    problems: list[Problem] = []
    for page in sorted(public_dir.glob("*.html")):
        problems.extend(check_page(page, facts))
    return problems
