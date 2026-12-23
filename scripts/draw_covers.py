"""Draw the three cover pictures on the hub page from the stories' own JSON.

Run: uv run python scripts/draw_covers.py
Writes public/img/cover-<story>.svg. The output depends only on public/data, and
tests/test_covers.py fails if a committed cover no longer matches it.
"""

import json
from math import cos, pi, sin
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[1] / "public"
W, H = 400, 440


def series(story: str, name: str) -> list[list]:
    data = json.loads((PUBLIC / "data" / f"{story}.json").read_text(encoding="utf-8"))
    return data["series"][name]["values"]


def svg(ground: str, body: list[str]) -> str:
    head = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">'
    back = f'<rect width="{W}" height="{H}" fill="{ground}"/>'
    return "\n".join([head, back, *body, "</svg>"]) + "\n"


def blend(stops: list[tuple[int, int, int]], t: float) -> str:
    """Colour at t (0 to 1) along evenly spaced stops."""
    t = min(max(t, 0), 1) * (len(stops) - 1)
    i = min(int(t), len(stops) - 2)
    mixed = (round(a + (b - a) * (t - i)) for a, b in zip(stops[i], stops[i + 1], strict=True))
    return "#" + "".join(f"{c:02x}" for c in mixed)


def label(x: float, y: float, text: str, fill: str, anchor: str = "start") -> str:
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" text-anchor="{anchor}" '
        f'font-family="system-ui, sans-serif" font-size="17" font-weight="600">{text}</text>'
    )


def grid() -> str:
    """Monthly generation from zero: total behind, then coal, then solar."""
    top = max(v for _, v in series("grid", "total"))

    def area(name: str, fill: str) -> str:
        values = series("grid", name)
        step = W / (len(values) - 1)
        line = " ".join(
            f"{i * step:.1f},{H - v / top * 350:.1f}" for i, (_, v) in enumerate(values)
        )
        return f'<polygon points="0,{H} {line} {W},{H}" fill="{fill}"/>'

    return svg(
        "#14304a",
        [
            area("total", "#2f5f86"),
            area("coal", "#0c1a28"),
            area("solar", "#ffc24a"),
            label(20, 150, "All electricity", "#cfe3f3"),
            label(20, 300, "Coal", "#cfe3f3"),
            label(20, 418, "Solar", "#ffc24a"),
        ],
    )


def heat() -> str:
    """One bar a year: days at or above 40 C in Delhi."""
    values = series("heat", "delhi_40")
    top = max(v for _, v in values)
    step = (W - 40) / len(values)
    stops = [(247, 178, 74), (232, 93, 44), (178, 24, 43)]
    bars = []
    for i, (_, v) in enumerate(values):
        h = v / top * 330
        bars.append(
            f'<rect x="{20 + i * step:.1f}" y="{H - 42 - h:.1f}" width="{step * 0.78:.1f}" '
            f'height="{h:.1f}" rx="2" fill="{blend(stops, v / top)}"/>'
        )
    first, last = values[0][0], values[-1][0]
    return svg(
        "#2b0f14",
        [*bars, label(20, 422, first, "#ffd9c2"), label(380, 422, last, "#ffd9c2", "end")],
    )


def air() -> str:
    """A ring a year, oldest inside; a segment a month, January at the top."""
    values = [(m, v) for m, v in series("air", "delhi")]
    first_year = int(values[0][0][:4])
    top = max(v for _, v in values if v is not None)
    stops = [(120, 205, 196), (240, 214, 120), (226, 110, 70), (120, 30, 80)]
    cx, cy, inner, width = W / 2, H / 2, 52, 12.2
    rings = []
    for month, v in values:
        if v is None:
            continue
        r0 = inner + (int(month[:4]) - first_year) * width
        r1 = r0 + width - 1.4
        a0 = (int(month[5:]) - 1.5) / 12 * 2 * pi - pi / 2 + 0.012
        a1 = a0 + 2 * pi / 12 - 0.024
        p = [
            f"{cx + r * cos(a):.1f} {cy + r * sin(a):.1f}"
            for r, a in ((r0, a0), (r1, a0), (r1, a1), (r0, a1))
        ]
        rings.append(
            f'<path d="M{p[0]}L{p[1]}A{r1:.1f} {r1:.1f} 0 0 1 {p[2]}L{p[3]}'
            f'A{r0:.1f} {r0:.1f} 0 0 0 {p[0]}Z" fill="{blend(stops, (v / top) ** 0.8)}"/>'
        )
    ink = "#dbe3f5"
    return svg(
        "#1a1c33",
        [*rings, label(200, 26, "Jan", ink, "middle"), label(200, 428, "Jul", ink, "middle")],
    )


COVERS = {"grid": grid, "heat": heat, "air": air}


def main() -> None:
    (PUBLIC / "img").mkdir(exist_ok=True)
    for story, draw in COVERS.items():
        path = PUBLIC / "img" / f"cover-{story}.svg"
        path.write_text(draw(), encoding="utf-8", newline="\n")
        print(path.name, f"{path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
