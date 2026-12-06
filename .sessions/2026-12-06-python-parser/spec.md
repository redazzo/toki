# Spec — toki checks Python, and checks itself

Agreed <pending S0 approval>. What must be true when this work is done.

## Problem

toki parses only TypeScript, so it cannot check its own repository (Python). The user wants to
use toki on toki: its coding sessions run `toki check` and get real findings.

## Scope

- A Python `Parser` adapter, and a parser factory that serves TypeScript and Python together.
- Python exclude globs and a language-neutral judge prompt, in a new shipped config.
- `toki status` says when no file under the source roots can be parsed.
- A logged experiment on toki's own code that checks the thresholds on Python.
- `toki setup` run on this repository.

## Not in scope

- A Python module map (pyproject packages, `__init__.py`): the F14 fallback stays (backlog).
- Re-implementation (reimpl-style) datasets for Python; only a planted set.
- Languages other than Python and TypeScript.
- Re-tuning anything for TypeScript.

## Acceptance criteria

- **A1** — When a Python file under a source root is parsed, toki produces function units and
  sub-blocks with tokens, statements and node counts that meet the `Parser` contract.
  _Check:_ `tests/test_py_parser.py`.
- **A2** — When a repository has both TypeScript and Python files, the index and the check
  take both, each by its own parser. _Check:_ a test through `map_units` and the build with a
  mixed repo fixture.
- **A3** — TypeScript results do not change: the TS parser's output, the frozen dataset
  manifests and every v2 test stay as they are. _Check:_ `scripts/check`
  (`test_ts_parser.py`, `test_fragment_cases.py`).
- **A4** — If no file under the source roots can be parsed, `toki status` reports a problem
  with its fix, and `toki check` warns. _Check:_ a status test. _Now:_ `toki status` in this
  repo says `ready`.
- **A5** — The judge prompt names no language, under a new prompt version, in a new shipped
  config that also carries the Python exclude globs; v1 and v2 are unchanged. _Check:_ config
  and judge tests.
- **A6** — Every threshold the new config uses for Python traces to a logged experiment entry
  on toki's own code, with its rule stated before the run. _Check:_ the log entry under
  `experiments/logs/` and the citations in the config header.
- **A7** — In this repository, `toki status` says `ready` with Python files counted, and
  `toki check` on a change that plants a copy of a toki function reports it. _Check:_ one
  manual run (needs the judge and the real index, which tests do not run).
- **A8** — This repository is set up: `.toki/config.toml` and the toki section of `CLAUDE.md`
  are committed. _Check:_ `toki status` and the files in the diff.
