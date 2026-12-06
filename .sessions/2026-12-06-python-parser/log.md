# Log

## 2026-12-06 — S0: analysis and planning

- Three read-only agents mapped: the Parser contract and ts_parser.py; TypeScript assumptions
  outside the parser (config, status, judge prompt, modules); the experiment tooling. Findings
  F1–F17 in `findings.md`.
- Surprise: `toki status` says `ready` in this repo although nothing here can be parsed (F7);
  the judge prompt names TypeScript (F5); all of `src/toki` is one F14 module (F9).
- Wrote `spec.md` (A1–A8), `plan.md` (S1–S6, with S5 split into S5a/S5b) and
  `decisions.md` (D1–D8).
- Moved the folder to `.sessions/` (D9) and opened a pull request on branch
  `chore/python-parser-plan` so the plan can be reviewed.
- Next: user approval of spec and plan (S0 stays `in progress`), then S1.

## 2026-12-06 — S0: plan revised after the PR #56 review

- Folded in the review: D5 decided (fix `module_of` now, new session S3b before S5a); D1,
  D2, D3, D4, D6, D7, D8 recommendations revised; D10 (docstrings) added; F18 (p5 untested on
  TypeScript) added; F4, F6, F7, F9, F15 extended; A3, A5, A6, A7 revised.
- `CLAUDE.md` "Stop points are enforced" brought in line with commit 8086278, which moved
  `git push` to `allow`.
- Next: S1, once the user approves the plan and says whether autopilot runs.

## 2026-12-06 — S1: shared tree-sitter base (autopilot)

- New `adapters/tree_sitter_common.py`: `UnitMaker` (units from byte offsets: code, tokens,
  statement nodes, char and line index, node counts), `text`, `name`, `header`,
  `named_spans(root, skipped)`, `leaf_kind(node, identifiers)`, `RawToken`, `RawStatement`;
  private `_CharIndex`/`_char_index`. `ts_parser._FileParse` subclasses `UnitMaker` and
  imports the module as `tsc`.
- Kept in `ts_parser.py` (deferred to S2, which reshapes the base for Python): the token loop
  (`_tokens`/`_template`, tied to TS literal tables and template strings), the walk, the
  sub-block symbol format `"{owner}.{kind}@{n}"` (`ts_parser.py` `_Pending.blocks`) and the
  functions-then-blocks order of `parse`. S2 should share the symbol format and the order
  rather than copy them, so the two languages cannot drift.
- A3: every unit of hono v4.13.19 (458 files, 4316 units, full repr plus exports) dumped
  before the move and after the review fixes: byte-identical (`cmp`). Script in the
  scratchpad, not committed.
- Checks: all PASS (`s1-checks.log`).
- Review: /simplify (4 angles) — fixed: `named_nodes` renamed `named_spans` (clashed with
  `model.named_nodes`), char index made private, four `as _x` aliases replaced by one module
  import, the ts_parser docstring paragraph that restated `UnitMaker` trimmed. Left: sub-block
  symbol and order (to S2, above); TS examples in two generic docstrings (cosmetic). Design
  read: none. /code-review low: none.
- Surprise: the backlog entry "Left by the hash-proof build" (fold the node count into the
  token walk, ~10% parse time) triggers on the next change to `ts_parser.py`; not done in a
  plain move. S2 may take it while reshaping the token walk, or leave it.
