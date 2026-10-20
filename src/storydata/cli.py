"""``storydata`` command line: fetch raw sources, build story JSON, check the prose numbers."""

from __future__ import annotations

import argparse
import importlib
import sys

from storydata.check import check_site

STORIES = ("grid", "heat", "air")


def _story_module(story_id: str):
    # Each story module exposes fetch() -> list[Source] and build() -> dict (a story document).
    return importlib.import_module(f"storydata.stories.{story_id}")


def cmd_fetch(args: argparse.Namespace) -> int:
    from storydata.common import record_sources

    for sid in args.stories:
        sources = _story_module(sid).fetch()
        record_sources(sid, sources)
        for s in sources:
            print(f"{sid}: {s.name}  {s.bytes:,} bytes  sha256 {s.sha256[:12]}…")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    from storydata.common import write_story

    for sid in args.stories:
        path = write_story(_story_module(sid).build())
        print(f"{sid}: wrote {path.relative_to(path.parents[2])} ({path.stat().st_size:,} bytes)")
    return 0


def cmd_check(_: argparse.Namespace) -> int:
    problems = check_site()
    for p in problems:
        print(p)
    if problems:
        print(f"{len(problems)} problem(s)")
        return 1
    print("every prose number matches the data")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="storydata", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn, helptext in (
        ("fetch", cmd_fetch, "download raw sources and record their SHA-256"),
        ("build", cmd_build, "reduce raw sources to public/data/<id>.json"),
    ):
        p = sub.add_parser(name, help=helptext)
        # No default here: argparse checks a list default against choices and rejects it.
        p.add_argument("stories", nargs="*", choices=STORIES, help="default: all stories")
        p.set_defaults(func=fn)
    p = sub.add_parser("check", help="every prose number equals a fact in the data")
    p.set_defaults(func=cmd_check)
    args = parser.parse_args(argv)
    if getattr(args, "stories", None) == []:
        args.stories = list(STORIES)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
