---
kind: record
date: 2026-12-08
status: current
---

# Building the experiments report

[README.md](./README.md) is the report's single source, with the figures in `figures/`.
`toki-experiments-report.html` and `toki-experiments-report.pdf` are built from them with the
commands below and never edited by hand. The figures are drawn by `build/figures.py`, never
by hand: figure 5 from the instruction experiment's captures under `experiments/logs/runs/`,
the others from the numbers their log entries give, each named in the script. Nothing here is part of the toki package or of `scripts/check`.

The build reuses the white paper's filter and stylesheet, `build/paper.lua` and
`build/paper.css` in [its folder](../2026-12-05-toki-white-paper/BUILD.md), so the two read
alike. The tools and their versions are listed there.

## Commands

Run from this folder:

```bash
python3 build/figures.py        # standard library only; writes figures/fig-*.svg

WP=../2026-12-05-toki-white-paper/build
pandoc README.md --from markdown --to html5 --standalone --embed-resources \
  --css "$WP/paper.css" --lua-filter "$WP/paper.lua" \
  --shift-heading-level-by=-1 --toc --toc-depth=2 \
  --syntax-highlighting=monochrome --metadata lang=en \
  -o toki-experiments-report.html

chromium --headless --no-sandbox --disable-gpu --no-pdf-header-footer \
  --print-to-pdf=toki-experiments-report.pdf "file://$PWD/toki-experiments-report.html"
```

With pandoc before 3.11, write `--highlight-style` for `--syntax-highlighting`.

## Checks after a build

```bash
grep -c '<svg' toki-experiments-report.html          # 5: every figure inline
grep -o 'src="[^"]*"' toki-experiments-report.html   # nothing: no external file loaded
pdfinfo toki-experiments-report.pdf                  # A4, title from the report's heading
```

Then open both files and look at every page and figure: no label overlapping another, no
table or figure clipped or split badly, and nothing too small to read. A figure whose caption
is not a single run of italics is not inlined (the filter's rule), so the first check catches it.
