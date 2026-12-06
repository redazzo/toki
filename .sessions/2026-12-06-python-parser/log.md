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

## 2026-12-06 — S2: Python parser adapter (autopilot)

- `adapters/py_parser.py` (`PythonParser`, `.py`/`.pyi`), `tests/test_py_parser.py` (19
  tests), dependency `tree-sitter-python` (and its import-linter `forbidden` entry). Not wired
  into `make_parser` (S3). D2, D3, D10 assumed as recommended.
- `tree_sitter_common.py` now also holds the walk (`TreeWalk` with language hooks, the
  sub-block symbol `<function>.<kind>@<n>`, functions-then-blocks order, `run`) and the token
  loop (`tokens` over a grammar's `TokenRules`, which also carries the node count's
  `uncounted` types and an optional `skip_if` for one node type, Python's docstrings).
- Choices: Python node counts leave out `block` nodes and string quotes, to stay comparable
  with TypeScript (a nested `def`/`class` statement counts one node fewer than its TS form);
  kinds `except` and `with`; `elif` gives an `if` block; functions under a top-level
  `if`/`try` count as top level for export. S5a's grammar comparison should check the counts.
- A1: tests, plus toki's own `src/`, `tests/`, `experiments/` (162 files): 2698 function
  units, 2461 sub-blocks, every token's text matching its offsets, no overlapping statements.
- A3: hono's 458 files / 4316 units byte-identical to the S1 baseline after every change,
  including the review fixes.
- Size: 8 files, about +920/−145 (lockfile and folder left out), over the 400-line limit; 335
  lines are tests and about 140 moved. Kept as one session: the plan scoped it so and the
  parts cannot ship apart. Flag in the final report.
- Checks: all PASS (`s2-checks.log`).
- Review: /simplify (4 angles) — fixed: skip test was a per-node call (TS parse 2–8% slower
  than S1; now ~1–3%, inlined with a comment); `skip` passed twice (tokens and node count) —
  folded into `TokenRules` with `uncounted`, read by a shared `TreeWalk.run`; `Pending.unit`
  replaced by `unit_id` (drops an assert); module-level `_LOOPS`/`_CLAUSES` dicts instead of
  per-call dicts; `_statements` branches merged; `_top_public` shared by `exports` and the
  walk; string-delimiter set named once; `_UNCOUNTED` comment and the reference made exact;
  TS wording out of generic docstrings. Left: test helpers `_parse`/`_functions` copied per
  test file (local idiom); `function_statements` hook could fold into `function_unit` (small
  gain). Design read: the inlined skip test (answered with the comment); ADR-0001 says
  grammars are chosen by approval — the approved plan is that approval. /code-review low:
  none.

## 2026-12-06 — S3: serve both languages; status sees parseable files (autopilot)

- `adapters/multi_parser.py`: `MultiParser(languages=LANGUAGES)`, each file to the first
  language whose suffixes match, each parser built (and cached) on first use, so `supports`
  loads no tree-sitter. `pipeline.make_parser()` returns it; new `pipeline.source_files`
  (supported and not excluded), used by `parse_at` and by status. `NO_CODE_TO_INDEX` names no
  language.
- `commands.py`: `_source_warnings` (was `_no_source_root`) and the status `source_roots`
  item share one rule, `_source_problem`: no file under the roots, or none parseable (A4).
  Status here: "src: 57 of the 1858 files at HEAD are under them, 52 of them parseable".
- Tests: `test_multi_parser.py` (dispatch, lazy build, suffix parity, no grammar loaded, a
  mixed TS + Python repo through `map_units` and `build_index`: A2); A4 cases in
  `test_status.py`, `test_check.py`. Docs: pipeline reference, configuration reference,
  four guides.
- Size: 13 files, about +315/−51, within the ~300 estimate.
- Behaviour note: `toki check` now always lists HEAD's files (one `git ls-tree`), even with
  no `source_roots`, so a repository with nothing parseable is warned.
- Checks: all PASS (`s3-checks.log`).
- Review: /simplify — fixed: the source rule copied in check and status (now
  `_source_problem`); the stale name `_no_source_root`; `tuple(roots)` per file; the
  hand-kept parser cache (now `functools.cache`). Left, to the backlog lines in `docs.md`:
  `toki setup`'s source folders ignore parseability; the language names sit in message text
  and `LANGUAGES` beside each parser's `supports` (test-guarded). Kept: counting parseable
  files in the check rather than `any()` (one pass, globs cached). Design read: none (the
  `LANGUAGES` copy noted, guarded by a test). /code-review low: none.

## 2026-12-06 — S3b: source roots of several segments (autopilot)

- `model.units.module_of`: a root may have several segments (`src/toki`), matched from the
  top of the path; of the roots that match, the longest is skipped; never the file name;
  leading/trailing slashes ignored. Single-segment roots unchanged (brute-force compare over
  short paths with `("src",)`: no difference), so hono and v0–v2 are unchanged.
- `under_root` (status count, check warning, sweep scope) already took multi-segment roots
  at any depth; the two rules stay different on purpose (backlog "Source roots below the top
  directory", narrowed; "The source-root warning tests roots at any depth", trimmed after S3).
- Tests: parametrised `test_module_of_roots` in `tests/test_model.py`. Docs: pipeline and
  configuration references, backlog.
- Size: 7 files, about +65/−22.
- Checks: all PASS (`s3b-checks.log`).
- Review: /simplify — fixed: the walrus-in-generator form of the match; a redundant test
  case. Left: per-call root splitting (microseconds; no cache). Design read: none (N4 holds
  for the shipped configs; slash-stripping now in the configuration reference).
  /code-review low: none.

## 2026-12-07 — S4: paused on the design read (autopilot)

- S4's work is in the working tree (p5, `PROOF_TELLING_PROMPTS` += p5, `configs/v3.toml`,
  tests, docs); checks passed; /simplify fixes applied; /code-review low: none.
- Design read conflicts: (1) ADR-0017 decision 8 names `p4` as the proof-telling prompt,
  whose system text is p1's byte for byte; p5 changes that text and joins
  `PROOF_TELLING_PROMPTS` — CLAUDE.md: "A change that needs a different one gets a new ADR
  first". (2) v3 ships Python exclude globs and p5 that no experiment chose ("a production
  setting must trace back to the experiment that chose it"); p5 is checked in S5b, the globs
  by no planned experiment. Fixed without asking: a guide clause that loosened that
  convention (reverted); a module-level assert (dropped; the test covers it).
- Waiting on the user for (1) and (2).

## 2026-12-07 — S4: config v3 (autopilot, resumed)

- p5 (`claude_judge.py`): p4 with "pairs of TypeScript code units" read "pairs of code
  units"; `PROOF_TELLING_PROMPTS` = {p4, p5}. `configs/v3.toml`: v2 + 11 Python-only exclude
  globs + `prompt_version = "p5"`; header says neither came from an experiment and p5 is
  untested on TypeScript; thresholds marked "carried over from TypeScript, not checked on
  Python". v1/v2 untouched; `DEFAULT_CONFIG` unchanged. Verdict cache keys on config and
  prompt version, so no v1/v2 entry is invalidated.
- Tests: p5 names no language and is p4 with that phrase changed; p5 tells a proven pair its
  proof as p4 does; v3 is v2 plus the globs and p5; the globs drop Python files only.
  Docs: configuration and pipeline references, README, two guides (the guide's worked
  example now makes v4 from v3).
- Size: 15 files, about +250/−36.
- Decisions: D13 (the user) — no ADR for p5 joining the proof-telling prompts; the record says
  so. D14 (the user) — the globs get a free check in S5a, logged, and v3's header cites it.
- Checks: all PASS (`s4-checks.log`).
- Review: /simplify — fixed: duplicate p1 hash pin dropped; v3-vs-v2 test made non-circular;
  local re-imports dropped; `.pyi` exclusion explained in v3 (the parser keeps `.pyi` for
  configs that keep stubs); glob comment shortened. Design read — fixed: a guide clause that
  let a setting cite no experiment (reverted); a module-level assert (dropped, the test
  covers it); raised and answered: D13, D14. /code-review low: none.

## 2026-12-07 — S5a: Python experiment, target and dataset (autopilot)

- Pin (D15, the user): local annotated tag `python-experiment-2026-12-07` on 4249a2a;
  `experiments/target.py` `TOKI` (and `TOKI_CONFIG`, `experiments/configs/v3-toki.toml` = v3
  with `source_roots = ["src/toki"]`); `.cache/targets/toki` seeded from the local repo.
  D6 assumed as recommended.
- Runner: any pinned target; `retrieval_config` keeps the config's prompt under hash proof
  (a `--retrieval` run under v3 crashed before). `common.under_roots` takes multi-segment
  roots, top-anchored like `module_of`.
- Generator: `partial_clones.py --target toki` (Python `Language`/`Plan`); dataset
  `partial-toki-v1`: 100 cases, 310 donors, 226 hosts (25 donors from each of four modules;
  `ports` gives none; 34 donors have 3 statements, under a 4-statement hash run). `partial-v1`
  regenerates byte-identical.
- `threshold_sweep.py`: `--dataset/--config/--run`; hash-proven pairs pass every cut;
  `keeps_all` reads cosine-route hits. New `python_grammar.py`: grammar comparison vs hono
  and the D14 glob check (written and tested; runs in S5b).
- Pre-registration `experiments/logs/2026-12-07-phase1-python-thresholds.md`: question, arms,
  commands, rules (floors comparable within 0.10 of hono's share; precision ≥ 0.80; 0.65
  holds if `keeps_all` ≥ 0.65 — a higher cut is reported, not adopted, since 30 cases are a
  sanity check and v3 serves TypeScript too: narrower than the plan's "highest cut", flag in
  the report; a glob dropping real source is raised with the user), 30 judged cases called a
  sanity check, SHA-256 of 17 files and the patch set (re-verified after the review fixes).
- Size: 14 files, about +740/−83 without the dataset (about 500 code and tests), over the
  limit; kept whole because the sweep's hash had to be frozen now. Flag in the report.
- Checks: all PASS (`s5a-checks.log`).
- Review: /simplify — fixed: session-folder IDs in permanent files (log, `python_grammar.py`,
  `v3-toki.toml`) restated in plain words; `TOKI_CONFIG` moved to `target.py`; glob check out
  of the target loop; misplaced `at_cut` docstring. Left: `Plan.config` callable; two
  `spread` helpers; `under_roots` copying `module_of`'s match (backlog line; the frozen
  `src/toki` files). Design read: hashes all match; the copied match (as above); "public"
  reworded until the tag is pushed. /code-review low (re-run on the six scripts, the first
  pass saw two): one nit fixed (the runner's error named only hono).

## 2026-12-07 — S5b: Python experiment, run and decide (autopilot)

- Split in three: a prep agent wrote the p4-vs-p5 pre-registration
  (`experiments/logs/2026-12-07-judge-prompt-p5.md`; `prompt_check.py` gained `agreement`),
  committed before its run (62c355d); the main session ran every command as pre-registered;
  a write-up agent added Metrics and Decision.
- Thresholds entry: floors 5 and 3 comparable with hono (0.621/0.637, 0.664/0.620); node
  floor 30 differs (0.253/0.436) and stays "carried over"; precision 29/29 = 1.0 (Wilson
  lower bound 0.883), recall 29/30; `keeps_all` 0.75, so 0.65 holds (0.75 reported, not
  adopted); no glob wrong for toki (two match only `tests/`, nine match nothing). Hits by
  route: 17 hash, 12 cosine (all cosine hits ≥ 0.995, so the cut sweep shows little; 16 of
  the 17 hash hits sit under 0.65). Retrieval screen: 99/100.
- p5 entry: "differs" on one rule — a unanimous flip on one wrong hono pair (p4 not
  actionable 3/3, p5 actionable 3/3); gap 0.016 within noise; the other rules hold at their
  bars. Goes to the user through D7; the user said not to stop overnight, so S6 takes D7's
  fallback (v2 stays the default; this repository extends v3).
- v3.toml: comments only (cites both entries; untested thresholds still marked). Backlog:
  "Re-check p5 against p4", "Hash proof's node floor on Python". Configuration reference.
- Harness bug left open for S6/close-out: `runner.FlagAllJudge.classify` reads
  `pair.scores.cosine`, which raises for a hash-only pair (p014 failed open in the retrieval
  screen; not in the judged sample); `runner.py` is frozen by hash here.
- Checks: all PASS (`s5b-checks.log`).
- Review: prompt_check change — /code-review low: none. An independent fact check of both
  entries against the raw outputs: one miscount fixed (16 of the 17 hash hits under 0.65,
  not 15); everything else matches; pre-registered sections untouched; v3 values unchanged.

## 2026-12-07 — S6: set toki up on itself; close-out (autopilot)

- D7 assumed: no default change (p5 "differs"); D8 assumed: no ADR. No version bump yet.
- `uv run toki setup --config v3 --yes`: `.toki/config.toml` (`extends = "v3"`,
  `source_roots` edited to `["src/toki"]`) and the toki section appended to `CLAUDE.md`
  word for word; one paragraph under "How to work here" ties it to the sessions and says to
  run `uv run toki` here (a released toki 0.2.0 has no v3). `.toki/` holds only the config.
- `commands._source_folders` now counts parseable files (`pipeline.source_files`), so setup
  proposes only folders toki can read (the S3 review's backlog line); test in `test_setup.py`.
- Manual check (A7): `toki status` ready ("src/toki: 59 of the 1984 files at HEAD are under
  them, 53 of them parseable"). Planted `model/sweep.py` `components` as a new adapter file:
  against `main` the check judged the whole 1.9 MB effort diff and failed open on its 1800 s
  budget; against the branch head it reported the plant (`reuse_existing`, high, with a
  verbatim hash proof). Plant removed; no trace. It also surfaced a real earlier copy of
  `components` in `experiments/sweep.py` (noted in the record).
- Close-out: the record `docs/records/2026/2026-12-06-python-support.md` (records index
  regenerated); backlog entries (Python module map, Python reimpl set, the experiment harness
  bugs, one rule for top-anchored roots; "Languages other than TypeScript and Python";
  check latency on long branches); docs and `site/` now say TypeScript and Python; CLAUDE.md
  overview and Modules; definition of done: no tick, status note. Ledger: no row open.
- Criteria: A1–A4, A6–A8 met; A5 met but for the default (p5 differs, so v2 stays default).
- Size: 14 files, about +360/−31.
- Checks: all PASS (`s6-checks.log`).
- Review: /simplify (4 angles) — none. Design read — none (nit: "changes code" vs the
  section's "more than comments"; the section decides). /code-review low — none.
