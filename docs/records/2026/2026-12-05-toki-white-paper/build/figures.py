# ruff: noqa
"""Write figures 9-14 of the toki white paper as plain SVG, from the values in build/data/*.csv.

Run from the paper's folder: python3 build/figures.py  (writes figures/fig-9 to fig-14).
"""

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "data"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent / "figures"

ACC = "#c2410c"
ACC_LIGHT = "#fbe7d8"
SLATE = "#3e4c59"
GREY = "#cbd2d9"
GREY_FILL = "#eef1f4"
TEXT = "#1f2933"
TEXT2 = "#52606d"
NOTE = "#7b8794"
FONT = "DejaVu Sans, Liberation Sans, Arial, sans-serif"


def rows(name):
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f))


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Svg:
    def __init__(self, n, title, desc):
        self.n, self.title, self.desc, self.parts = n, title, desc, []

    def add(self, s):
        self.parts.append("  " + s)

    def text(self, x, y, s, size=13, fill=TEXT, anchor=None, bold=False, italic=False):
        a = f' text-anchor="{anchor}"' if anchor else ""
        b = ' font-weight="bold"' if bold else ""
        i = ' font-style="italic"' if italic else ""
        self.add(
            f'<text x="{x:g}" y="{y:g}" font-size="{size}"{a}{b}{i} fill="{fill}">{esc(s)}</text>'
        )

    def rect(self, x, y, w, h, fill, stroke=None, sw=1.5):
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}"{st}/>')

    def box(self, x, y, size, col, filled):
        if filled:
            self.rect(x, y, size, size, col)
        else:
            self.rect(x + 0.75, y + 0.75, size - 1.5, size - 1.5, "#ffffff", col, 1.5)

    def line(self, x1, y1, x2, y2, stroke=GREY, sw=1, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{stroke}" stroke-width="{sw}"{d}/>'
        )

    def circle(self, cx, cy, r, fill, stroke=None, sw=1.5):
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.add(f'<circle cx="{cx:g}" cy="{cy:g}" r="{r:g}" fill="{fill}"{st}/>')

    def comment(self, s):
        self.parts.append("")
        self.add(f"<!-- {s} -->")

    def write(self, name, height):
        n = self.n
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 {height:g}" width="720" '
            f'height="{height:g}" role="img" aria-labelledby="f{n}-title f{n}-desc" font-family="{FONT}">\n'
            f'  <title id="f{n}-title">{esc(self.title)}</title>\n'
            f'  <desc id="f{n}-desc">{esc(self.desc)}</desc>\n'
            f'  <rect x="0" y="0" width="720" height="{height:g}" fill="#ffffff"/>\n'
        )
        (OUT / name).write_text(head + "\n".join(self.parts) + "\n</svg>\n")


# ---------------------------------------------------------------- Figure 9: pipeline choices
def fig9():
    models = rows("models.csv")
    instr = rows("instruction.csv")
    hashes = rows("hash.csv")
    q, u = models
    reached, dropped = int(hashes[0]["worth_reached"]), int(hashes[0]["worth_dropped_by_floor"])
    desc = (
        "Three panels, read top to bottom. a, the embedding model (E4): Qwen3-0.6B scored MAP@R "
        f"{q['map_r_poj104']} on POJ-104 against UniXcoder's {u['map_r_poj104']}, and found "
        f"{q['hono_recall_hits']} of {q['hono_recall_of']} hits on hono's re-implementation sets against "
        f"{u['hono_recall_hits']} of {u['hono_recall_of']}. b, the embedding instruction (EI): pairs "
        "at the cut that keeps every hit, plain and with the instruction: "
        + "; ".join(
            f"{r['set']} {int(r['plain']):,} and {int(r['instructed']):,}, {round(float(r['pct_fewer']))}% fewer"
            for r in instr
        )
        + "; no hit lost. c, hash proof (S1): extra pairs per patch with runs at 30 nodes: "
        + ", ".join(f"{r['repo']} {r['extra_pairs_per_patch']}" for r in hashes)
        + f"; the runs reach {reached} of the {dropped} worth copies that the statement floor drops."
    )
    s = Svg(9, "Figure 9. The choices behind the pipeline", desc)

    s.comment("a. embedding model; MAP@R 1.0 = 220px, hits 30 = 200px")
    s.text(20, 26, "a. Embedding model (E4)", 15, bold=True)
    s.text(150, 52, "MAP@R on POJ-104", 13, TEXT2)
    s.text(450, 52, "Hits found on hono (of 30)", 13, TEXT2)
    for i, (m, col) in enumerate(((q, ACC), (u, SLATE))):
        y = 66 + i * 30
        s.text(20, y + 14, m["model"], 13)
        w = float(m["map_r_poj104"]) * 220
        s.rect(150, y, w, 18, col)
        s.text(150 + w + 6, y + 14, m["map_r_poj104"], 13)
        w2 = int(m["hono_recall_hits"]) / int(m["hono_recall_of"]) * 200
        s.rect(450, y, 200, 18, GREY_FILL)
        s.rect(450, y, w2, 18, col)
        s.text(450 + 200 + 6, y + 14, m["hono_recall_hits"], 13)
    s.line(150, 60, 150, 132, TEXT2)
    s.line(450, 60, 450, 132, TEXT2)
    s.line(20, 152, 700, 152, GREY, 1, "4 4")

    s.comment("b. embedding instruction; 1,600 pairs = 330px")
    top = 180
    s.text(
        20,
        top,
        "b. Embedding instruction (EI): pairs at the cut that keeps every hit",
        15,
        bold=True,
    )
    s.rect(220, top + 14, 14, 12, SLATE)
    s.text(240, top + 25, "plain code", 13)
    s.rect(340, top + 14, 14, 12, ACC)
    s.text(360, top + 25, "with the instruction", 13)
    scale = 330 / 1600
    for i, r in enumerate(instr):
        y = top + 44 + i * 52
        s.text(20, y + 22, r["set"], 13)
        for j, (key, col) in enumerate((("plain", SLATE), ("instructed", ACC))):
            w = int(r[key]) * scale
            s.rect(220, y + j * 20, w, 16, col)
            s.text(220 + w + 6, y + j * 20 + 13, f"{int(r[key]):,}", 12, TEXT2)
        s.text(700, y + 33, f"{round(float(r['pct_fewer']))}% fewer", 13, ACC, "end", bold=True)
    s.line(220, top + 38, 220, top + 44 + 3 * 52 - 10, TEXT2)
    s.text(20, top + 44 + 3 * 52 + 8, "No hit lost on any set.", 12, NOTE)
    s.line(20, 404, 700, 404, GREY, 1, "4 4")

    s.comment("c. hash proof; 0.25 extra pairs per patch = 300px")
    top = 432
    s.text(20, top, "c. Hash proof (S1): runs at 30 nodes", 15, bold=True)
    s.text(150, top + 26, "Extra pairs per patch", 13, TEXT2)
    for i, r in enumerate(hashes):
        y = top + 38 + i * 26
        s.text(20, y + 13, r["repo"], 13)
        w = float(r["extra_pairs_per_patch"]) / 0.25 * 300
        s.rect(150, y, w, 16, SLATE)
        s.text(150 + w + 6, y + 13, r["extra_pairs_per_patch"], 13)
    s.line(150, top + 34, 150, top + 38 + 3 * 26, TEXT2)
    y = top + 140
    s.text(
        20,
        y,
        f"Worth copies the statement floor drops: the runs reach {reached} of {dropped}",
        13,
        TEXT2,
    )
    for k in range(dropped):
        s.box(20 + k * 22, y + 12, 16, ACC, k < reached)
    s.text(
        20 + dropped * 22 + 8,
        y + 25,
        f"filled: reached ({reached}); open: not reached ({dropped - reached})",
        12,
        TEXT2,
    )
    s.write("fig-9-pipeline-choices.svg", y + 44)


# ---------------------------------------------------------------- Figure 10: the search cut
def fig10():
    cut = rows("cut.csv")
    x0, slot = 90, 55
    desc = (
        "Two bar charts over the same eleven search cuts, 0.70 to 0.80, measured on 1,124 distinct pairs "
        "from 296 saved check runs on four public repositories. Top, the pairs each cut drops: "
        + ", ".join(f"{r['cut']} {r['dropped']} ({r['dropped_pct']}%)" for r in cut)
        + ". Bottom, the real copies each cut loses, planted copies included: "
        + ", ".join(f"{r['cut']} {r['real_lost']}" for r in cut)
        + "; without the planted ones: "
        + ", ".join(r["real_lost_unplanted"] for r in cut)
        + ". The chosen cut, 0.70, is marked in the accent colour; it loses none. Over 0.75 the losses "
        "are a floor, since the unlabelled pairs lost there were not read."
    )
    s = Svg(10, "Figure 10. What each search cut drops and loses", desc)
    s.rect(x0, 34, slot, 432, ACC_LIGHT)
    s.text(x0 + slot / 2, 26, "chosen", 12, ACC, "middle", bold=True)

    def axis(y_base):
        s.line(x0, y_base, x0 + slot * len(cut), y_base, TEXT2)
        for i, r in enumerate(cut):
            s.text(x0 + slot * i + slot / 2, y_base + 18, r["cut"], 12, TEXT, "middle")

    s.comment("top: pairs dropped, 787 = 120px")
    s.text(20, 56, "Pairs", 13, TEXT2)
    s.text(20, 72, "dropped", 13, TEXT2)
    s.text(20, 88, "(of 1,124)", 12, NOTE)
    base = 208
    for i, r in enumerate(cut):
        h = int(r["dropped"]) / 787 * 120
        cx = x0 + slot * i + slot / 2
        if h:
            s.rect(cx - 15, base - h, 30, h, SLATE)
        s.text(cx, base - h - 20, r["dropped"], 12, TEXT, "middle")
        s.text(cx, base - h - 6, f"{r['dropped_pct']}%", 11, TEXT2, "middle")
    axis(base)

    s.comment("bottom: real copies lost, 17 = 130px; slate not planted, grey planted")
    s.text(20, 266, "Real", 13, TEXT2)
    s.text(20, 282, "copies", 13, TEXT2)
    s.text(20, 298, "lost", 13, TEXT2)
    base = 440
    unit = 130 / 17
    for i, r in enumerate(cut):
        cx = x0 + slot * i + slot / 2
        un, tot = int(r["real_lost_unplanted"]), int(r["real_lost"])
        h1, h2 = un * unit, (tot - un) * unit
        if h1:
            s.rect(cx - 15, base - h1, 30, h1, SLATE)
        gap = 2 if h1 and h2 else 0
        if h2:
            s.rect(cx - 15, base - h1 - gap - h2, 30, h2, GREY)
        top = base - h1 - gap - h2
        if tot == 0:
            s.text(cx, top - 6, "none", 12, ACC, "middle", bold=True)
        else:
            s.text(cx, top - 6, str(tot), 12, TEXT, "middle")
    axis(base)
    xa, xb = x0 + slot * 6 + 4, x0 + slot * 11 - 4
    s.line(xa, 252, xb, 252, NOTE, 1)
    s.line(xa, 252, xa, 258, NOTE, 1)
    s.line(xb, 252, xb, 258, NOTE, 1)
    s.text(
        (xa + xb) / 2, 246, "a floor: unlabelled pairs lost here were not read", 11, NOTE, "middle"
    )
    s.text(x0 + slot * 5.5, 488, "Search cut (cosine)", 13, TEXT2, "middle")
    s.rect(90, 500, 14, 12, SLATE)
    s.text(110, 511, "real copy", 12)
    s.rect(190, 500, 14, 12, GREY)
    s.text(210, 511, "planted copy", 12)
    s.write("fig-10-search-cut.svg", 524)


# ---------------------------------------------------------------- Figure 11: copies by cosine
def fig11():
    copies = rows("copies.csv")
    lo, hi = 0.60, 0.80
    px0, px1 = 400, 660

    def xof(c):
        return px0 + (c - lo) / (hi - lo) * (px1 - px0)

    desc = (
        "A dot plot of twelve labelled copies, each placed at its cosine on an axis from 0.60 to 0.80, "
        "with the search cut at 0.70 drawn in the accent colour. Filled dots are real copies, open dots "
        "planted ones: "
        + "; ".join(f"{r['pair']} {r['cosine']} ({r['kind']})" for r in copies)
        + ". The two under the cut, a copied block at 0.611 and a planted re-write at 0.659, can be found "
        "only by a proof."
    )
    n = len(copies)
    top, step = 48, 28
    yb = top + n * step
    s = Svg(11, "Figure 11. Labelled copies by their cosine", desc)
    s.rect(px0, top - 14, xof(0.70) - px0, n * step + 4, GREY_FILL)
    s.text((px0 + xof(0.70)) / 2, top - 22, "under the cut", 12, TEXT2, "middle")
    s.text((xof(0.70) + px1) / 2, top - 22, "paired by the search", 12, TEXT2, "middle")
    for t in (0.60, 0.65, 0.75, 0.80):
        s.line(xof(t), top - 14, xof(t), yb - 10, GREY, 1, "2 3")
    for t in (0.60, 0.65, 0.70, 0.75, 0.80):
        s.text(xof(t), yb + 8, f"{t:.2f}", 12, TEXT, "middle")
    s.line(xof(0.70), top - 14, xof(0.70), yb - 10, ACC, 2)
    s.text(xof(0.70), yb + 26, "cut 0.70", 12, ACC, "middle", bold=True)
    s.line(px0, yb - 10, px1, yb - 10, TEXT2)
    for i, r in enumerate(copies):
        y = top + i * step
        c = float(r["cosine"])
        s.text(px0 - 12, y + 4, r["pair"], 12, TEXT, "end")
        if r["kind"] == "real":
            s.circle(xof(c), y, 6, SLATE)
        else:
            s.circle(xof(c), y, 5.5, "#ffffff", SLATE, 2)
        s.text(xof(c) + 10, y + 4, r["cosine"], 12, TEXT2)
    s.circle(px0 + 6, yb + 50, 6, SLATE)
    s.text(px0 + 18, yb + 54, "real copy", 12)
    s.circle(px0 + 106, yb + 50, 5.5, "#ffffff", SLATE, 2)
    s.text(px0 + 118, yb + 54, "planted copy", 12)
    s.text(20, yb + 54, "Under the cut, only a proof finds a copy.", 12, NOTE)
    s.text(20, yb + 72, "Cosines: Qwen3-Embedding-0.6B with the instruction of v6.", 12, NOTE)
    s.write("fig-11-copies-by-cosine.svg", yb + 86)


# ---------------------------------------------------------------- Figure 12: agent decisions
def fig12():
    agent = rows("agent.csv")
    studies = {
        "Trial": "Trial: six cases from hono and redis-py history, earlier instruction text",
        "Rerun": "Rerun: the same six cases, current text, two runs each",
        "X4": "X4: six of the sweep's commits, one session with the report and one without",
    }

    def arm(r):
        return "with toki" if r["arm"] == "toki" else r["arm"]

    desc = (
        "Each square is one case in one run. A filled square is a decision that matched what the "
        "maintainers later did; an open square one that did not. Accent squares are sessions with toki's "
        "findings or the sweep's report; slate squares sessions without. "
        + "; ".join(
            f"{r['study']}, {r['measure'].lower()}, {arm(r)}: {r['matched']} of {r['cases']}"
            for r in agent
        )
        + "."
    )
    s = Svg(12, "Figure 12. The agent's decisions against the maintainers'", desc)
    y = 30
    current = None
    for r in agent:
        if r["study"] != current:
            current = r["study"]
            if y > 30:
                y += 24
            s.text(20, y, studies[current], 14, bold=True)
            y += 12
        col = ACC if r["arm_group"] == "with" else SLATE
        s.text(36, y + 15, r["measure"], 13)
        s.text(270, y + 15, arm(r), 13, TEXT2)
        m, n = int(r["matched"]), int(r["cases"])
        for k in range(n):
            s.box(390 + k * 24, y + 2, 18, col, k < m)
        s.text(390 + n * 24 + 8, y + 16, f"{m} of {n}", 13, TEXT, bold=True)
        y += 28
    y += 18
    s.line(20, y - 8, 700, y - 8, GREY, 1, "4 4")
    s.box(20, y + 6, 16, ACC, True)
    s.text(44, y + 19, "with toki or the report, matched", 12)
    s.box(300, y + 6, 16, ACC, False)
    s.text(324, y + 19, "with toki or the report, did not match", 12)
    s.box(20, y + 32, 16, SLATE, True)
    s.text(44, y + 45, "without, matched", 12)
    s.box(300, y + 32, 16, SLATE, False)
    s.text(324, y + 45, "without, did not match", 12)
    s.text(20, y + 72, "Mirrors kept: pairs the maintainers keep apart on purpose.", 12, NOTE)
    s.write("fig-12-agent-decisions.svg", y + 86)


# ---------------------------------------------------------------- Figure 13: the sweep
def fig13():
    prec = rows("sweep_precision.csv")
    rec = rows("sweep_recall.csv")
    repo = {
        "E1": "hono",
        "E2": "redis-py",
        "E3": "redis-py",
        "E4": "redis-py",
        "K1": "redis-py",
        "K2": "redis-py",
        "L1": "redis-py",
        "L2": "toki",
    }
    kind = {"E": "later consolidated", "K": "mirror kept", "L": "fixed on one side"}

    def outcome(r):
        if r["listed"] == "yes":
            return f"rank {r['first_hit_rank']} of {r['groups']}"
        return f"not listed, {r['miss_reason']}"

    desc = (
        "Two panels. a, precision (X3): 100 groups sampled by repository and layer, each judged right, "
        "partly right or wrong: "
        + "; ".join(
            f"{r['stratum']}, {r['sampled']} of {r['population']} sampled: {r['right']} right, "
            f"{r['partly']} partly, {r['wrong']} wrong"
            for r in prec
        )
        + ". Every copy group was right. b, recall (X2): for each of eight commits, the rank of the first "
        "group that holds the target among all the groups the sweep listed: "
        + "; ".join(
            f"{r['case']} ({repo[r['case']]}, {kind[r['case'][0]]}) {outcome(r)}" for r in rec
        )
        + ". Six of eight listed."
    )
    s = Svg(13, "Figure 13. The sweep's precision and recall", desc)
    s.comment("a. precision; 11px per group")
    s.text(20, 26, "a. Precision (X3): 100 sampled groups", 15, bold=True)
    lx = [(ACC, "#ffffff", "right"), (GREY, TEXT, "partly right"), (SLATE, "#ffffff", "wrong")]
    x = 200
    for col, _, name in lx:
        s.rect(x, 36, 14, 12, col)
        s.text(x + 20, 47, name, 12)
        x += 30 + len(name) * 7.5
    u = 11
    for i, r in enumerate(prec):
        y = 64 + i * 38
        s.text(20, y + 14, r["stratum"], 13)
        s.text(20, y + 29, f"{r['sampled']} of {r['population']} groups", 11, NOTE)
        x = 200
        for key, (col, ink, _) in zip(("right", "partly", "wrong"), lx):
            v = int(r[key])
            if v:
                s.rect(x, y, v * u, 20, col)
                s.text(x + v * u / 2, y + 15, str(v), 12, ink, "middle")
                x += v * u + 2
        s.text(x + 6, y + 15, f"{r['right']} of {r['sampled']} right", 12, TEXT2)
    tot = {k: sum(int(r[k]) for r in prec) for k in ("right", "partly", "wrong")}
    cr = sum(int(r["right"]) for r in prec if r["layer"] == "copies")
    cn = sum(int(r["sampled"]) for r in prec if r["layer"] == "copies")
    nr = sum(int(r["right"]) for r in prec if r["layer"] == "near")
    nn = sum(int(r["sampled"]) for r in prec if r["layer"] == "near")
    y = 64 + len(prec) * 38 + 10
    s.text(
        20,
        y,
        f"All: {tot['right']} right, {tot['partly']} partly right, {tot['wrong']} wrong. "
        f"Copy groups {cr} of {cn} right; near-copy groups {nr} of {nn}.",
        12,
        TEXT2,
    )
    s.line(20, y + 18, 700, y + 18, GREY, 1, "4 4")

    s.comment("b. recall; track length = groups listed, 834 = 360px")
    top = y + 46
    s.text(20, top, "b. Recall (X2): rank of the first group holding the target", 15, bold=True)
    sc = 360 / 834
    for i, r in enumerate(rec):
        yy = top + 22 + i * 34
        s.text(20, yy + 13, f"{r['case']}  {repo[r['case']]}", 13)
        s.text(20, yy + 27, kind[r["case"][0]], 11, NOTE)
        if r["listed"] == "yes":
            g, k = int(r["groups"]), int(r["first_hit_rank"])
            s.rect(200, yy + 6, g * sc, 6, GREY)
            s.circle(200 + k * sc, yy + 9, 6, ACC)
            s.text(max(200 + g * sc, 200 + k * sc + 6) + 10, yy + 14, f"rank {k} of {g}", 12, TEXT)
        else:
            s.text(
                200,
                yy + 14,
                f"not listed: missed by the {r['miss_reason']}",
                12,
                SLATE,
                italic=True,
            )
    yy = top + 22 + len(rec) * 34 + 6
    s.circle(206, yy, 6, ACC)
    s.text(218, yy + 4, "first group holding the target", 12)
    s.rect(440, yy - 3, 30, 6, GREY)
    s.text(478, yy + 4, "all groups, in report order", 12)
    s.text(20, yy + 26, "Six of the eight targets listed, in both of two runs.", 12, NOTE)
    s.write("fig-13-sweep-precision-recall.svg", yy + 40)


# ---------------------------------------------------------------- Figure 14: in use
def fig14():
    fixes = rows("sweep_fixes.csv")
    in_use = rows("in_use.csv")
    order, by = [], {}
    for r in fixes:
        if r["fix"] not in by:
            order.append(r["fix"])
            by[r["fix"]] = []
        by[r["fix"]].append(r)
    groups = int(fixes[0]["groups"])
    counts = [int(r["count"]) for r in in_use]

    def ranks(f):
        return ("ranks " if len(by[f]) > 1 else "rank ") + ", ".join(r["place"] for r in by[f])

    desc = (
        f"Two panels. a, the sweep's {groups} groups in report order, and the ranks of the groups behind "
        "each of the three fixes it led to: "
        + "; ".join(f"{f} at {ranks(f)} ({by[f][0]['effect']})" for f in order)
        + ". The user confirmed the evaluation client and the job error handlers as real copies, and "
        "approved the request timeout's fix without answering whether it was a copy. b, the check's "
        f"{sum(counts)} findings over the four fix branches, each a square, all decided keep by the agent: "
        + "; ".join(f"{r['group']} {r['count']}" for r in in_use)
        + "."
    )
    s = Svg(14, "Figure 14. In use: the sweep's three fixes and the check's 35 findings", desc)
    s.comment(f"a. ranks 1-{groups} over 370px from x=320")
    s.text(
        20, 26, f"a. The sweep: {groups} groups; the three fixes it led to, by rank", 15, bold=True
    )
    x0, w = 320, 370

    def xof(rank):
        return x0 + (rank - 1) / (groups - 1) * w

    for i, f in enumerate(order):
        y = 52 + i * 52
        r0 = by[f][0]
        s.text(20, y + 14, f, 13, bold=True)
        s.text(20, y + 30, r0["effect"], 12, TEXT2)
        note = (
            "the user confirmed a real copy"
            if r0["confirmed_copy"] == "yes"
            else "fix approved; copy question not answered"
        )
        s.text(20, y + 44, note, 11, NOTE)
        s.rect(x0, y + 10, w, 6, GREY_FILL, GREY, 1)
        for r in by[f]:
            s.rect(xof(int(r["place"])) - 1.5, y + 2, 3, 22, ACC)
        s.text(xof(int(by[f][-1]["place"])) + 8, y + 18, ranks(f), 12)
    yb = 52 + len(order) * 52
    s.line(x0, yb, x0 + w, yb, TEXT2)
    for t in (1, 25, 50, 75, groups):
        s.line(xof(t), yb, xof(t), yb + 4, TEXT2)
        s.text(xof(t), yb + 18, str(t), 11, TEXT, "middle")
    s.text(x0 + w / 2, yb + 34, "rank in the report", 12, TEXT2, "middle")
    s.line(20, yb + 50, 700, yb + 50, GREY, 1, "4 4")

    s.comment(f"b. {sum(counts)} squares, one per finding")
    top = yb + 78
    s.text(
        20,
        top,
        f"b. The check: {sum(counts)} findings on four fix branches, all decided keep",
        15,
        bold=True,
    )
    styles = [(ACC, True), (SLATE, True), (NOTE, False)]
    y = top + 18
    k = 0
    for (col, filled), c in zip(styles, counts):
        for _ in range(c):
            s.box(20 + k * 19, y, 15, col, filled)
            k += 1
    texts = [
        f"{counts[0]} real copies, both proven ones among them: kept",
        f"{counts[1]} not copies",
        f"{counts[2]} not answered by the user",
    ]
    for i, ((col, filled), t) in enumerate(zip(styles, texts)):
        yy = y + 32 + i * 22
        s.box(20, yy, 15, col, filled)
        s.text(44, yy + 12, t, 12)
    s.text(
        20,
        y + 112,
        "The user answered 11, chosen rather than sampled, and agreed with keep on every one.",
        12,
        NOTE,
    )
    s.write("fig-14-in-use.svg", y + 126)


for fig in (fig9, fig10, fig11, fig12, fig13, fig14):
    fig()
