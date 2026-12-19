---
kind: record
date: 2026-12-05
status: current
---

# Building the toki white paper

[README.md](./README.md) is the paper's single source. `toki-white-paper.html` and
`toki-white-paper.pdf` are built from it with the commands below and never edited by hand.
Nothing here is part of the toki package; `scripts/check` only lints and formats `build/figures.py`.

## Files

| File | What |
|---|---|
| `README.md` | The paper, in pandoc Markdown that GitHub also renders |
| `figures/fig-*.svg` | One SVG per figure. `fig-1` to `fig-8` are written by hand (no drawing tool, so no other source); `fig-9` to `fig-14` are written by `build/figures.py`. The file numbers are those of the long edition of 2026-12-18; the shortened paper shows seven of them (`fig-3`, `4`, `6`, `10`, `12`, `13`, `14`) as Figures 1 to 7, and the rest stay for the record and its history |
| `build/figures.py` | Writes `fig-9` to `fig-14` from `build/data/*.csv` (Python 3, standard library only) |
| `build/data/*.csv` | The values behind `fig-9` to `fig-14`, taken from the long edition's Table 2, its experiment logs and the first-use record |
| `build/paper.lua` | Pandoc filter: inlines each SVG in a `<figure>` with its caption, captions the tables, and turns links to repository files into plain text |
| `build/paper.css` | The one layout for screen and print: text column, A4 pages, page numbers, no figure or table split across pages |
| `toki-white-paper.html` | Self-contained: inline CSS and SVG, system fonts, no script or network request |
| `toki-white-paper.pdf` | Printed from that HTML by headless Chromium |

## Tools

- pandoc 3.1.3 or 3.11 (needs 3.x: the filter reads pandoc's `Figure` block). 3.11 warns that
  `--highlight-style` is deprecated in favour of `--syntax-highlighting`; the build still works.
- Chromium 158 (headless), with DejaVu fonts installed. Page numbers use CSS `@page` margin
  boxes, which Chromium supports from version 131.

## Commands

Run from this folder. After a change to `build/data/*.csv` or `build/figures.py`, first
redraw `fig-9` to `fig-14` (it overwrites them):

```bash
python3 build/figures.py
```

Then build the HTML and the PDF:

```bash
pandoc README.md --from markdown --to html5 --standalone --embed-resources \
  --css build/paper.css --lua-filter build/paper.lua \
  --shift-heading-level-by=-1 --toc --toc-depth=2 \
  --highlight-style=monochrome --metadata lang=en \
  -o toki-white-paper.html

chromium --headless --no-sandbox --disable-gpu --no-pdf-header-footer \
  --print-to-pdf=toki-white-paper.pdf "file://$PWD/toki-white-paper.html"
```

`--no-pdf-header-footer` drops Chromium's own date and URL lines; the page number comes from
the stylesheet. In the cloud container the paper was built in, `chromium` is
`/opt/pw-browsers/chromium`.

## Checks after a build

```bash
grep -c '<svg' toki-white-paper.html          # 7: every figure inline
grep -o 'src="[^"]*"' toki-white-paper.html   # nothing: no external file loaded
pdfinfo toki-white-paper.pdf                  # A4, title from the paper's heading
```

Then open both files and look at every page and figure: nothing clipped, overlapping or too
small to read, and each figure matching its caption and the text.
