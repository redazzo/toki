---
kind: record
date: 2026-12-06
status: current
---

# toki checks Python, and checks itself

**Date:** 2026-12-06 to 2026-12-07 · **Status:** done on branch `feat/python-parser`, not yet
merged; no version bump yet. **Before it:** [the CLI redesign](./2026-12-06-cli-redesign/README.md).

toki parsed only TypeScript, so it could not check its own repository, which is Python. The
user wanted toki used on toki: its coding sessions run `toki check` and get real findings.
That needed a Python parser, a parser that serves both languages, settings that fit Python,
a check of the thresholds on Python code, and toki set up on this repository.

How it works now: the [pipeline reference](../../reference/diff-check-pipeline.md) (the
Adapters table, "The TypeScript parser", "The Python parser", the shared helpers, `toki
status` and `toki setup`) and the [configuration reference](../../reference/configuration.md)
(`v3`, the exclude globs, `prompt_version`, `source_roots`). This record holds what was built,
in what order, what was measured and what was decided on the way.

## What was built

| Step | Commit | What |
|---|---|---|
| 1 | `338132d` | The language-generic half of the TypeScript parser moved into `adapters/tree_sitter_common.py` (units from byte offsets, character and line index, node counts), a plain move. Every unit of hono v4.13.19 (458 files, 4316 units) dumped before and after: byte-identical. |
| 2 | `a1bfea0` | `adapters/py_parser.py`, `PythonParser` for `.py` and `.pyi`, on the shared base, which now also holds the walk (`TreeWalk`, sub-block symbols, functions then sub-blocks) and the token loop; dependency `tree-sitter-python`. hono's dump still byte-identical; on toki's own 162 Python files it gives 2698 function units and 2461 sub-blocks. Python node counts leave out `block` nodes and string quotes, to stay comparable with TypeScript's. |
| 3 | `3a4f0ad` | `adapters/multi_parser.py`, `MultiParser`: one `Parser` over both languages, each grammar loaded on first parse, so `toki status` stays light; `pipeline.make_parser` returns it. `pipeline.source_files` (the files a parser reads and `exclude_globs` keeps); `toki status` counts the parseable files under the source roots and reports a problem when there is none, and `toki check` warns the same. The "no code to index" message names no language. |
| 4 | `6c03a7a` | `module_of` takes a source root of several segments (`src/toki`), matched from the top of the path, the longest match skipped; single-segment roots as before, so hono and every shipped config are unchanged. A repository naming a multi-segment root now gets its check modules from the folder below that root. |
| 5 | `4249a2a` | Judge prompt `p5`, `p4` with "pairs of TypeScript code units" read "pairs of code units", added to the proof-telling prompts; shipped config `v3`: `v2` plus 11 Python-only exclude globs plus `p5`. Not the default. |
| 6 | `d1024c5` | toki pinned as an experiment target (local tag `python-experiment-2026-12-07` on `4249a2a`, pushed with the branch); the runner takes any pinned target; a Python partial-clone generator and its set `partial-toki-v1` (100 planted cases); `experiments/python_grammar.py`; the threshold check pre-registered. |
| 7 | `62c355d`, `c3bc990` | The p4-against-p5 check pre-registered before its run, then both checks run and logged; `v3`'s comments cite both entries (its values unchanged). |
| 8 | this branch | toki set up on this repository (`.toki/config.toml` extending `v3` with `source_roots = ["src/toki"]`, and the toki section of `CLAUDE.md`); `toki setup` proposes a source folder only when it holds a file toki parses; the docs and the public site say TypeScript and Python. |

Tests: `tests/test_py_parser.py` (one test per rule, after `test_ts_parser.py`),
`tests/test_multi_parser.py` (dispatch, lazy build, a mixed TypeScript and Python repository
through `map_units` and the index build), the parseable-file cases in `test_status.py` and
`test_check.py`, the multi-segment roots in `test_model.py`, `v3` and `p5` in the config and
judge tests, and a source folder holding nothing parseable in `test_setup.py`. The TypeScript
tests and the frozen dataset manifests pass unchanged.

## What was measured

Both checks ran on public code only, each with its rule committed before its run.

- **Thresholds on Python**
  ([entry](../../../experiments/logs/2026-12-07-phase1-python-thresholds.md)), on toki's own
  code at the pinned commit. The statement floors cut a share comparable to hono's (functions
  under 5 statements 0.62 against 0.64; sub-blocks under 3, 0.66 against 0.62). Hash proof's
  node floor of 30 does not (0.25 of toki's 4-statement runs under it against 0.44 of hono's),
  so it stays marked "carried over from TypeScript". Precision on 30 judged cases, called a
  sanity check and not a tuning before the run: 29 of 29, recall 29 of 30. The 0.65 cut keeps
  every hit a cut could lose, so it holds. Hits came 17 by hash proof and 12 by cosine, every
  cosine hit at 0.995 or more, so the cut was barely exercised. No Python exclude glob drops a
  source file of toki; two drop only its tests and nine match none of its files.
- **p5 against p4** ([entry](../../../experiments/logs/2026-12-07-judge-prompt-p5.md)), on 27
  labelled hono pairs, 3 calls each. "Differs": the prompts agree within noise overall (gap
  0.016), but one pair labelled not worth went from `intentional` on all three `p4` calls to
  actionable on all three `p5` calls, which the rule counts as a difference.

## Checked by hand

In this repository, `toki status` says `ready` with `src/toki: 59 of the 1984 files at HEAD
are under them, 53 of them parseable`. A planted copy, `components` from `model/sweep.py`
copied as a new function into a new file under `adapters/`, was then checked with
`toki check`. Against `main` it judged the whole branch (eight commits, a 1.9 MB diff), ran
out of its 1800 s budget while judging and failed open, as it should
([backlog](../../backlog.md#check-latency-git-model-load-and-batching)). Against the
branch's own head (`--main feat/python-parser`), so only the uncommitted work, it gave three
findings on the plant: `reuse_existing` (confidence high) against `model/sweep.py`
`components`, with the proof "the largest matched run is a verbatim copy"; `extract_shared`
against `components` in `experiments/sweep.py`, a real earlier copy of the same union-find;
and a weaker `reuse_existing` against `roll_up`, which calls `components`. The plant was
deleted after.

## Decisions taken along the way

- **Move the generic tree-sitter code out first.** A plain move before the Python parser, so
  the second parser is written once on a shared base; the Python work then reshaped the base
  where Python needed it, rather than hooks being designed ahead of it.
- **What a Python file exports.** The names in `__all__` when it is a literal list or tuple
  of strings, else the top-level names without a leading `_`; a dunder is public when its
  class is; a function nested in a function is not exported; re-exports wait for a Python
  module map.
- **A lambda is not a unit.** Its body is one expression, so it can never reach the
  statement floors.
- **A docstring counts as a comment.** No token, no statement and no node, as the TypeScript
  parser treats doc comments, so the floors stay comparable.
- **One `v3` for both languages.** A repository has one config, so a Python-only one could not
  serve a mixed repository. Its new globs end in `.py` or `.pyi`, so it indexes the same
  TypeScript files as `v2`, and a test holds that.
- **Fix source roots of several segments now.** Without it all of `src/toki` was one module;
  with `source_roots = ["src/toki"]` toki's own code splits into `adapters`, `model`,
  `ports`, `stages` and the top-level files.
- **No ADR for `p5`.** ADR-0017's decision on telling the judge a proof names `p4`; `p5`
  joins the proof-telling prompts without a new ADR, because it tells the proof exactly as
  `p4` does (the user's answer). Nor for the work as a whole: a parser behind the existing
  port fits the design, and the default config does not change.
- **The Python exclude globs were checked on real code.** They came from common layouts, not
  an experiment, so a free step of the threshold check listed the files of toki each one
  drops, and `v3`'s header cites it.
- **The experiment scope.** Planted copies only, as many as the generator gave up to 100; a
  free retrieval screen on all of them, the judge on 30, hits reported by route.
- **`v2` stays the default.** `v3` was to become the default only if the threshold check
  passed and `p5` matched `p4` within noise; `p5` came out "differs", so `v2` stays the
  default and this repository's config extends `v3` instead. It is easy to reverse once the
  re-check passes. Repositories already set up keep the version their `.toki/config.toml`
  names.
- **Pinning an unpushed target.** toki was pinned by a local annotated tag on `4249a2a`, the
  clone seeded from the local repository; the tag is pushed with the branch.
- **How the work ran.** It ran as planned sessions on one branch, committed locally and
  pushed once at the end, with the planning folder committed so the plan could be reviewed
  in a pull request.

## Changes from the plan

- `v3` did not become the default (above), so no version bump came with this work.
- The threshold check's rule for the cut was narrower than the plan: 0.65 holds if it keeps
  every cosine-route hit, and a higher cut is reported, not adopted, since 30 cases are a
  sanity check and `v3` serves TypeScript too.

## What is left

- Make `p5` (and so `v3`) eligible as the default —
  [backlog entry](../../backlog.md#re-check-p5-against-p4). Until then a Python repository
  is set up with `toki setup --config v3`.
- Hash proof's node floor on Python —
  [backlog entry](../../backlog.md#hash-proofs-node-floor-on-python).
- A module map for Python — [backlog entry](../../backlog.md#a-module-map-for-python).
- A re-implementation set for Python —
  [backlog entry](../../backlog.md#a-re-implementation-set-for-python).
- The experiment harness's two faults (the flag-all judge on a proven pair, the plant's
  indent) — [backlog entry](../../backlog.md#the-experiment-harness-after-the-python-check).
- One rule for top-anchored roots —
  [backlog entry](../../backlog.md#one-rule-for-top-anchored-roots).
- A third language — [backlog entry](../../backlog.md#languages-other-than-typescript-and-python).
- A release with `v3`: the toki installed from 0.2.0 has no `v3`, so in this repository it
  reports the config as unreadable; until a release carries it, this repository runs
  `uv run toki` (`CLAUDE.md`, "How to work here").
