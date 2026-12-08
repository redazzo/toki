"""Draw the experiments report's figures as SVG (see ../BUILD.md).

Standard library only. Run from the report's folder: `python3 build/figures.py`. It writes
`figures/fig-*.svg`. Figure 5 reads the instruction experiment's captures from
`experiments/logs/runs/`; the others hold the counts their entries log, each with its source.
Colours and fonts are the white paper's (its `build/paper.css`): grey for the baseline, the
accent for the change.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent
OUT = REPORT / "figures"
RUNS = REPORT.parents[3] / "experiments/logs/runs/2026-12-07-e4-embedding-instruction"

INK = "#1f2933"
INK2 = "#52606d"
GRID = "#cbd2d9"
BASE = "#7b8794"
ACCENT = "#c2410c"
FONT = "DejaVu Sans, Liberation Sans, Arial, sans-serif"
W = 720
TICKS = (0, 0.25, 0.5, 0.75, 1.0)


class Svg:
    def __init__(self, name: str, height: int, title: str, desc: str) -> None:
        self.name, self.h = name, height
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" '
            f'width="{W}" height="{height}" role="img" aria-labelledby="{name}-t {name}-d" '
            f'font-family="{FONT}">',
            f'<title id="{name}-t">{escape(title)}</title>',
            f'<desc id="{name}-d">{escape(desc)}</desc>',
            f'<rect x="0" y="0" width="{W}" height="{height}" fill="#ffffff"/>',
        ]

    def text(
        self,
        x: float,
        y: float,
        s: str,
        size: int = 13,
        fill: str = INK,
        anchor: str = "start",
        weight: str = "normal",
        halo: bool = False,
    ) -> None:
        """A line of text; with `halo`, a white outline keeps it legible over lines."""
        h = ' paint-order="stroke" stroke="#ffffff" stroke-width="4"' if halo else ""
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}"{h}>{escape(s)}</text>'
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        stroke: str = GRID,
        width: float = 1,
        dash: str = "",
    ) -> None:
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{width}"{d}/>'
        )

    def bar_h(self, x: float, y: float, w: float, h: float, fill: str) -> None:
        """A horizontal bar anchored at x, its far end rounded."""
        r = min(4.0, w / 2, h / 2)
        self.parts.append(
            f'<path d="M{x:.1f},{y:.1f} h{w - r:.1f} a{r},{r} 0 0 1 {r},{r} v{h - 2 * r:.1f} '
            f'a{r},{r} 0 0 1 {-r},{r} h{-(w - r):.1f} z" fill="{fill}"/>'
        )

    def bar_v(self, x: float, base: float, w: float, h: float, fill: str) -> None:
        """A vertical bar standing on base, its top rounded."""
        r = min(4.0, w / 2, h / 2)
        self.parts.append(
            f'<path d="M{x:.1f},{base:.1f} v{-(h - r):.1f} a{r},{r} 0 0 1 {r},{-r} '
            f'h{w - 2 * r:.1f} a{r},{r} 0 0 1 {r},{r} v{h - r:.1f} z" fill="{fill}"/>'
        )

    def poly(self, pts: list[tuple[float, float]], stroke: str) -> None:
        p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        self.parts.append(
            f'<polyline points="{p}" fill="none" stroke="{stroke}" stroke-width="2" '
            'stroke-linejoin="round"/>'
        )

    def dot(self, x: float, y: float, fill: str) -> None:
        self.parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{fill}" stroke="#ffffff" '
            'stroke-width="2"/>'
        )

    def legend(self, x: float, y: float, items: list[tuple[str, str]]) -> None:
        for label, colour in items:
            self.parts.append(
                f'<rect x="{x:.1f}" y="{y - 10:.1f}" width="12" height="12" rx="2" '
                f'fill="{colour}"/>'
            )
            self.text(x + 18, y, label, 12, INK2)
            x += 30 + 7 * len(label)  # about 7 px a character at 12 px

    def save(self) -> None:
        OUT.mkdir(exist_ok=True)
        (OUT / f"{self.name}.svg").write_text("\n".join([*self.parts, "</svg>"]) + "\n")


def pct(n: int, d: int) -> str:
    """n of d as a whole percentage, halves rounded up."""
    return f"{(200 * n + d) // (2 * d)}%"


def fig1() -> None:
    """E1: the right match first, by what is embedded (reimpl-v2, the 84 cases with a new name;
    the entry logs 0.917, 0.905, 0.881, 0.750, 0.690, which are these counts of 84)."""
    n = 84
    rows = [
        ("Original code (chosen)", 77, ACCENT),
        ("Original and normalised together", 76, BASE),
        ("Original code, whitened", 74, BASE),
        ("Normalised code, whitened", 63, BASE),
        ("Normalised code", 58, BASE),
    ]
    s = Svg(
        "fig-1",
        280,
        "Figure 1. What to embed",
        "Horizontal bars: the share of cases whose right match came first, on reimpl-v2's "
        "84 cases with a new name. Original code 77 (92%), original and normalised together "
        "76 (90%), original whitened 74 (88%), normalised whitened 63 (75%), normalised 58 (69%).",
    )
    left, right, top, bh, gap = 250, W - 70, 30, 26, 14
    scale = right - left
    bottom = top + len(rows) * (bh + gap)
    for t in TICKS:
        x = left + t * scale
        s.line(x, top - 6, x, bottom - gap + 4)
        s.text(x, bottom + 14, f"{round(t * 100)}%", 11, INK2, "middle")
    for i, (label, k, colour) in enumerate(rows):
        y = top + i * (bh + gap)
        s.text(left - 10, y + bh / 2 + 4, label, 13, INK, "end")
        s.bar_h(left, y, k / n * scale, bh, colour)
        s.text(left + k / n * scale + 6, y + bh / 2 + 4, pct(k, n), 12, INK)
    s.text(left, s.h - 8, "Right match ranked first (recall@1)", 12, INK2)
    s.save()


Count = tuple[int, int]


def grouped(
    name: str,
    title: str,
    desc: str,
    groups: list[tuple[str, Count, Count]],
    legend: list[tuple[str, str]],
    axis: str,
    bar: tuple[float, str] | None = None,
) -> None:
    """Grouped vertical bars, baseline then change, each labelled with its count and share."""
    s = Svg(name, 330, title, desc)
    left, right, top, base = 70, W - 30, 50, 270
    span = base - top
    s.legend(left, 22, legend)
    for t in TICKS:
        y = base - t * span
        s.line(left, y, right, y)
        s.text(left - 8, y + 4, f"{round(t * 100)}%", 11, INK2, "end")
    gw = (right - left) / len(groups)
    bw = min(92.0, gw / 3.2)
    labels = []
    for i, (label, a, b) in enumerate(groups):
        cx = left + gw * (i + 0.5)
        for (k, n), colour, x in ((a, BASE, cx - bw - 1), (b, ACCENT, cx + 1)):
            s.bar_v(x, base, bw, k / n * span, colour)
            labels.append((x + bw / 2, base - k / n * span - 6, f"{k}/{n} ({pct(k, n)})"))
        s.text(cx, base + 20, label, 13, INK, "middle")
    if bar is not None:
        y = base - bar[0] * span
        s.line(left, y, right, y, INK, 1.2, "5 4")
        s.text(left + 4, y - 6, bar[1], 11, INK, halo=True)
    for x, y, lab in labels:
        s.text(x, y, lab, 12, INK, "middle", halo=True)
    s.text(left, s.h - 10, axis, 12, INK2)
    s.save()


def fig2() -> None:
    """Fragment options (verbatim, reading ii) and windows on real fragments."""
    grouped(
        "fig-2",
        "Figure 2. Statement windows, planted and real fragments",
        "Grouped bars: the share of copied fragments found. Planted verbatim fragments: v1 "
        "alone 10 of 60, v1 with windows 56 of 60. Real fragments from three repositories: v1 "
        "alone 75 of 126, v1 with windows 76 of 126.",
        [
            ("Planted verbatim fragments", (10, 60), (56, 60)),
            ("Real copied fragments", (75, 126), (76, 126)),
        ],
        [("v1 alone", BASE), ("v1 with statement windows", ACCENT)],
        "Share of copied fragments found",
    )


def fig3() -> None:
    """The judge told the hash proof (told_strict against p1), held-out pairs."""
    grouped(
        "fig-3",
        "Figure 3. Telling the judge what the hash proved",
        "Grouped bars: the share of proven copies the judge called actionable. Copies labelled "
        "worth acting on: p1 17 of 58, told 30 of 58. Copies labelled not worth: p1 1 of 39, "
        "told 2 of 39.",
        [
            ("Labelled worth acting on", (17, 58), (30, 58)),
            ("Labelled not worth acting on", (1, 39), (2, 39)),
        ],
        [("p1, not told", BASE), ("told the proof (p4)", ACCENT)],
        "Share the judge called actionable",
    )


def fig4() -> None:
    """Sweep step 1, pooled after the audit, with and without hono's deliberate copies."""
    grouped(
        "fig-4",
        "Figure 4. The sweep's precision, with and without deliberate copies",
        "Grouped bars: the share of the sweep's groups worth acting on after the audit, pooled "
        "over hono and a private repository, against a bar of 80%. Copy groups: 20 of 35 with "
        "every group, 20 of 20 with deliberate copies left out. Near-copy groups: 22 of 29, "
        "and 22 of 24.",
        [("Copy groups", (20, 35), (20, 20)), ("Near-copy groups", (22, 29), (22, 24))],
        [("every group", BASE), ("deliberate copies left out", ACCENT)],
        "Share of groups worth acting on",
        bar=(0.8, "step 1's bar, 80%"),
    )


ARMS = (("plain", BASE), ("instructed", ACCENT))
LO, HI = 0.50, 0.95
PW, PH = 290, 170


def left_at(cases: list[dict], cut: float) -> int:
    """The pairs a cut leaves for the judge: proven ones at every cut. A copy of
    `experiments/instruction_check.py`'s `left_at`, kept here so the script needs no venv;
    fig5 checks it against the logged score."""
    return sum(proven or c >= cut for case in cases for c, proven, _ in case["pairs"])


def at(origin: tuple[float, float], ymax: int, c: float, v: int) -> tuple[float, float]:
    """A panel's point for cut c and v pairs."""
    ox, oy = origin
    return ox + (c - LO) / (HI - LO) * PW, oy + PH - v / ymax * PH


def fig5() -> None:
    """The instruction experiment: pairs left for the judge at each cut, by dataset and arm."""
    sets = [
        ("reimpl-v1", "reimpl-v1 (TypeScript)"),
        ("reimpl-v2", "reimpl-v2 (TypeScript)"),
        ("partial-v1", "partial-v1 (TypeScript)"),
        ("partial-toki-v1", "partial-toki-v1 (Python)"),
    ]
    score = json.loads((RUNS / "score.json").read_text())
    cuts = [round(LO + i * 0.01, 2) for i in range(round((HI - LO) / 0.01) + 1)]
    s = Svg(
        "fig-5",
        520,
        "Figure 5. Pairs left for the judge, with and without the instruction",
        "Four small line charts, one per dataset, of the pairs left for the judge at each "
        "similarity cut from 0.50 to 0.95, plain embedding in grey and instructed in the "
        "accent. A dot marks each arm's cut that keeps every hit: 0.66 plain, 0.71 "
        "instructed. On the three TypeScript sets the two lines nearly overlap; on the "
        "Python set the instructed line is lower at every cut.",
    )
    s.legend(70, 22, [("plain (v3)", BASE), ("instructed (v4's embedding)", ACCENT)])
    s.text(W - 30, 22, "dot: the arm's cut that keeps every hit", 11, INK2, "end")
    origins = [(70, 60), (410, 60), (70, 300), (410, 300)]
    for (key, label), origin in zip(sets, origins, strict=True):
        ox, oy = origin
        data = {
            arm: json.loads((RUNS / f"{arm}-{key}.json").read_text())["cases"] for arm, _ in ARMS
        }
        series = {arm: [left_at(data[arm], c) for c in cuts] for arm in data}
        ymax = -(-max(max(v) for v in series.values()) // 500) * 500
        s.text(ox, oy - 8, label, 13, INK, weight="bold")
        for t in range(0, ymax + 1, 500 if ymax <= 2500 else 1000):
            y = oy + PH - t / ymax * PH
            s.line(ox, y, ox + PW, y)
            s.text(ox - 6, y + 4, f"{t:,}", 10, INK2, "end")
        for c in (0.5, 0.6, 0.7, 0.8, 0.9):
            s.text(at(origin, ymax, c, 0)[0], oy + PH + 16, f"{c:.1f}", 10, INK2, "middle")
        for arm, colour in ARMS:
            s.poly([at(origin, ymax, c, v) for c, v in zip(cuts, series[arm], strict=True)], colour)
        for arm, colour in ARMS:
            k = score["cuts"][arm]["keeps_all"]
            v = left_at(data[arm], k)
            logged = score["datasets"][arm][key]["at"]["keeps_all"]["pairs"]
            assert v == logged, f"{arm} {key}: {v} pairs, the score logs {logged}"
            x, y = at(origin, ymax, k, v)
            s.dot(x, y, colour)
            s.text(x + 7, y - 7, f"{v:,}", 11, INK, halo=True)
    s.text(70, s.h - 10, "Similarity cut (x) against pairs the judge must read (y)", 12, INK2)
    s.save()


if __name__ == "__main__":
    for f in (fig1, fig2, fig3, fig4, fig5):
        f()
