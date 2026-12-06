# Plan

7 sessions after S0. Clear context between them (marked ✂). Each session is one branch,
sized by `simple-session`, "Check the size".
Order: the refactor first so the Python parser is written once on the shared base; then the
parser; then wiring and status so a check can see Python; then the config the experiment
needs; then the experiment (split in two: build the dataset, then run and decide); then set
toki up on itself and close out, last so the docs describe the final state.

Status values: `todo`, `in progress`, `done`, `skipped`.

## Design

- **Style:** pipes and filters unchanged; hexagonal edges. The Python parser is a new adapter
  behind the existing `Parser` port (`ports/parser.py`), which the Style already allows. The
  composite that serves both languages is also an adapter implementing `Parser`; stages keep
  seeing one `Parser` and route nothing themselves.
- **Modules touched:**
  - `adapters/tree_sitter_common.py` (new): the language-generic walk, unit making, char/line
    index, token and named-node scans, taken out of `ts_parser.py` (F3).
  - `adapters/ts_parser.py`: keeps only TypeScript tables and rules, on the shared base; output
    byte-identical (A3).
  - `adapters/py_parser.py` (new): Python tables and rules (F4).
  - `adapters/multi_parser.py` (new): `MultiParser(parsers)`, dispatching `parse`/`exports` to
    the first parser whose `supports` matches.
  - `pipeline.py`: `make_parser()` returns `MultiParser([TypeScriptParser(), PythonParser()])`;
    `NO_CODE_TO_INDEX` names no language (F8).
  - `commands.py`: status counts parseable files under the roots (F7), through a
    `pipeline` function so `commands.py` still builds no adapter (ADR-0021).
  - `adapters/claude_judge.py` (and the CLI judge if it shares the text): prompt p5 with no
    language name (F5).
  - `model/config.py` + `configs/v3.toml` (new): v2 + Python globs + p5 (F6, D4).
  - `cli.py`: `DEFAULT_CONFIG` (D7, S6 only).
  - `experiments/`: a target pin for toki, a target parameter in `runner.py`/`common.py`, a
    Python partial-clone generator, the log entry (F14, F15).
  - `pyproject.toml`: `tree-sitter-python`; import-linter contracts for the new modules.
- **Reused:** the port and model types as they are (`Unit`, `Token`, `StatementNode`,
  `FileExports`); `fingerprint.abstract_tokens`, `statement_runs`, `prepare`, `function_of`
  (language-neutral, F2/F12); `experiments/runner.py` scoring, `threshold_sweep.py`,
  `judge_check.py`, `llm.py`, `common.py`; `tests/test_ts_parser.py` as the test template;
  `tests/fixtures/git_repo.py`.
- **New:** `tree_sitter_common.py` (shared base: nothing in `model/` fits, since it touches
  tree-sitter and must stay in `adapters/`); `py_parser.py`; `multi_parser.py` (the factory
  must return one `Parser`); `v3.toml` (N4: a changed value needs a new version).
- **Boundaries and constraints at risk:**
  - Stages import no adapter: the composite lives in `adapters/`, chosen in `pipeline.py`.
  - `commands.py` builds no port implementation: the parseable count goes through a
    `pipeline` function.
  - N4: v1/v2 stay unchanged; every new value lives in v3 and cites its experiment.
  - N5 / ADR-0007, ADR-0014, ADR-0020: the judge sends toki's code to Anthropic; toki is
    public and cleared. Pin it in `experiments/target.py`.
  - ADR-0017 hash proof: `hash_min_nodes` counts named nodes, which are grammar-specific; S5
    checks it on Python.
  - N1 precision first: the experiment's rule is precision ≥ 80%, stated before the run.
  - `test_fragment_cases.py` frozen manifests (A3).

---

## S0 — Analysis and planning — `in progress`

## S1 — Shared tree-sitter base (F3, A3) — `todo`

Branch: `refactor/tree-sitter-common`
Needs: none

Ask D1 first.

1. Verify F3 (read `adapters/ts_parser.py`).
2. Move the language-generic parts into `adapters/tree_sitter_common.py`, configured by tables
   and hooks; `ts_parser.py` keeps the TS tables and rules.
3. No behaviour change: `tests/test_ts_parser.py`, the frozen manifests and every test pass
   untouched. Add an import-linter entry if needed.
4. Update the pipeline reference's TypeScript parser section if it names moved helpers; rows
   in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

Size: ≈330 moved lines; if the diff counts over the limit, it is a pure move and says so.
User involvement: approve commit and merge.

✂ **Clear context.**

## S2 — Python parser adapter (F2, F4, A1) — `todo`

Branch: `feat/python-parser`
Needs: S1

Ask D2, D3 first.

1. Add `tree-sitter-python` to `pyproject.toml`; `uv sync`.
2. Write `adapters/py_parser.py` on the shared base: units, scopes, sub-blocks, statements,
   tokens and literal types, node counts, exports (D2).
3. `tests/test_py_parser.py`, mirroring `test_ts_parser.py` rule by rule (F17).
4. Add "The Python parser" section to `docs/reference/diff-check-pipeline.md` beside the
   TypeScript one, and the adapters row; rows in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

Not wired yet: nothing calls it outside tests.
User involvement: approve commit and merge.

✂ **Clear context.**

## S3 — Serve both languages; status sees parseable files (F1, F7, F8, A2, A4) — `todo`

Branch: `feat/multi-language-parser`
Needs: S2

1. `adapters/multi_parser.py`; `make_parser()` returns it; tests with a mixed TS + Python repo
   fixture through `map_units` and the build (A2).
2. `NO_CODE_TO_INDEX` names no language; fix the quote in `running-a-sweep.md`.
3. `toki status`: count files under the roots that a parser supports and that are not
   excluded; a problem with its fix when none is (A4). Same for the `check` warning.
4. Docs: pipeline reference (ports, status), the check and sweep guides where they say
   TypeScript only; rows in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

Note: after S3, a check on a Python repo runs under v2's TS-shaped globs and prompt; v3 comes
in S4.
User involvement: approve commit and merge.

✂ **Clear context.**

## S4 — Config v3: Python globs and a language-neutral prompt (F5, F6, A5) — `todo`

Branch: `feat/config-v3`
Needs: S3

Ask D4, D5 first.

1. Judge prompt p5 with no language name, in both judges if they share it; the p4 text stays
   for v1/v2.
2. `configs/v3.toml`: v2 + Python exclude globs + `prompt_version = "p5"`, header citing
   where each value comes from; thresholds as v2's, marked "to be checked on Python in S5".
3. Tests: v3 loads, v1/v2 unchanged, prompt p5 has no language.
4. Configuration reference (the glob list, v3); backlog entry for F9 if D5 says leave it;
   rows in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

User involvement: approve commit and merge.

✂ **Clear context.**

## S5a — Python experiment: target and dataset (F14, F15, A6) — `todo`

Branch: `feat/python-experiment-dataset`
Needs: S4

Ask D6 first.

1. Pin toki in `experiments/target.py` (a commit after S4); a target parameter in
   `runner.py` and `common.load_target_units` (hono stays the default).
2. A Python partial-clone generator (port of `partial_clones.py` to Python node kinds), its
   tests; generate the 30-case set with `--seed 20261121` and commit the dataset.
3. Commit the pre-registration: question, arms (v3 as is; floors around the current values),
   the rule (precision ≥ 80%; highest 0.05 cut keeping every hit), frozen script hashes.
4. Experiments README for the new target; rows in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

User involvement: approve commit and merge.

✂ **Clear context.**

## S5b — Python experiment: run and decide (F13, F15, A6) — `todo`

Branch: `feat/python-experiment-run`
Needs: S5a

1. Retrieval-only screen (free). Then one judged run under v3 (≈1.5 h, the `claude` CLI; run
   it in the background). Then `threshold_sweep` on cached verdicts.
2. Write the log entry (Question, Arms, Dataset snapshot, Config, Metrics, Decision) and its
   row in `experiments/logs/README.md`.
3. If the rule picks other values, ship them as a new config version (or v3 if v3 is not yet
   released) and cite the entry in its header. If precision misses the rule, stop and raise it
   with the user: that decides D7.
4. Rows in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

User involvement: approve commit and merge; read the result before D7.

✂ **Clear context.**

## S6 — Set toki up on itself; close out (A7, A8) — `todo`

Branch: `feat/toki-on-toki`
Needs: S5b

Ask D7, D8 first.

1. If D7 says so, `DEFAULT_CONFIG = "v3"` and the docs that name v2 as the default; version
   bump.
2. `toki setup` here: `.toki/config.toml` and the toki section of `CLAUDE.md` (read the
   section against the Yotamake instructions before keeping it).
3. Manual check (A7): `toki status` says ready with Python counted; plant a copy of a toki
   function in a scratch change, `toki check` reports it; undo the plant.
4. Close-out from `docs.md`: docs and site pages that say TypeScript only (F16), the record
   in `docs/records/`, backlog entries (Python module map F10, reimpl set, F12, F9 if left),
   remove or update the "Languages other than TypeScript" backlog entry; the definition of
   done if it earns a tick.
5. `scripts/check` and the review, then propose commit, version bump and merge.

User involvement: the manual check, approve commit, tag and merge; delete the folder.
