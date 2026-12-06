# Spec — toki checks Python, and checks itself

Agreed <pending S0 approval>. What must be true when this work is done.

## Problem

toki parses only TypeScript, so it cannot check its own repository (Python). The user wants to
use toki on toki: its coding sessions run `toki check` and get real findings.

## Scope

- A Python `Parser` adapter, and a parser factory that serves TypeScript and Python together.
- `module_of` takes a source root of several segments (`src/toki`), so toki's own code splits
  into modules (D5).
- Python exclude globs and a language-neutral judge prompt, in a new shipped config.
- `toki status` says when no file under the source roots can be parsed.
- A logged experiment on toki's own code that checks the thresholds on Python.
- `toki setup` run on this repository.

## Not in scope

- A Python module map (pyproject packages, `__init__.py`): the F14 fallback stays (backlog).
- Re-implementation (reimpl-style) datasets for Python; only a planted set.
- Languages other than Python and TypeScript.
- Re-tuning anything for TypeScript. The one TS-visible change is the judge prompt's wording
  (p5), checked against p4 on hono (A5).

## Acceptance criteria

- **A1** — When a Python file under a source root is parsed, toki produces function units and
  sub-blocks with tokens, statements and node counts that meet the `Parser` contract.
  _Check:_ `tests/test_py_parser.py`.
- **A2** — When a repository has both TypeScript and Python files, the index and the check
  take both, each by its own parser. _Check:_ a test through `map_units` and the build with a
  mixed repo fixture.
- **A3** — TypeScript results do not change: the TS parser's output, the frozen dataset
  manifests and every v2 test stay as they are. _Check:_ `scripts/check`
  (`test_ts_parser.py`, `test_fragment_cases.py`), and in S1 a one-off local dump of every
  unit of hono at its pinned commit, compared before and after the move.
- **A4** — If no file under the source roots can be parsed, `toki status` reports a problem
  with its fix, and `toki check` warns. _Check:_ a status test. _Now:_ `toki status` in this
  repo says `ready`.
- **A5** — The judge prompt names no language, under a new prompt version (p5, in
  `PROOF_TELLING_PROMPTS`), in a new shipped config that also carries the Python exclude globs;
  v3 indexes the same TypeScript files as v2; v1 and v2 are unchanged; on hono pairs p5's
  verdicts match p4's within noise. _Check:_ config and judge tests (a proven pair is told its
  proof under p5; v3's globs drop no `.ts` file v2 keeps), and a logged p4-vs-p5 run on hono.
- **A6** — The thresholds the experiment tests on Python (`embedding_threshold`, and the
  floors `min_statements`, `min_block_statements`, `hash_min_nodes` through the grammar
  comparison) trace to a logged entry on toki's own code, its rule stated before the run and
  its 30 judged cases called a sanity check, not a tuning. v3's header marks every other
  threshold "carried over from TypeScript, not checked on Python". _Check:_ the log entry under
  `experiments/logs/` and the config header.
- **A7** — In this repository, `toki status` says `ready` with Python files counted, and
  `toki check` on a change that plants a copy of a toki function reports it; this repo's
  modules are `adapters`, `model`, `ports`, `stages` and `""` under `source_roots =
  ["src/toki"]`. _Check:_ one
  manual run (needs the judge and the real index, which tests do not run).
- **A8** — This repository is set up: `.toki/config.toml` and the toki section of `CLAUDE.md`
  are committed. _Check:_ `toki status` and the files in the diff.
