# Plan

8 sessions after S0 (revised after the PR #56 review). Clear context between them (marked ✂). Each session is one branch,
sized by `simple-session`, "Check the size".
Order: the refactor first so the Python parser is written once on the shared base; then the
parser; then wiring and status so a check can see Python; S3b (multi-segment source roots,
independent of S1–S3) before the experiment, whose generator needs toki split into modules;
then the config the experiment needs (S3 and S4 merge close together, since between them a
Python repo is checked under v2's TypeScript prompt and globs); then the experiment (split in two: build the dataset, then run and decide); then set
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
    the first parser whose `supports` matches; it builds each parser lazily, so `toki status`
    tests suffixes without loading tree-sitter (`pipeline.py:905`).
  - `pipeline.py`: `make_parser()` returns `MultiParser([TypeScriptParser(), PythonParser()])`;
    `NO_CODE_TO_INDEX` names no language (F8).
  - `commands.py`: status counts parseable files under the roots (F7), through a
    `pipeline` function so `commands.py` still builds no adapter (ADR-0021).
  - `adapters/claude_judge.py` (and the CLI judge if it shares the text): prompt p5 with no
    language name (F5).
  - `model/units.py`: `module_of` takes roots of several segments, longest match skipped
    (F9, D5).
  - `model/config.py` + `configs/v3.toml` (new): v2 + Python-only globs + p5, and p5 in
    `PROOF_TELLING_PROMPTS` (F6, D4).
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
  - N4: v1/v2 stay unchanged; every new value lives in v3 and cites its experiment; v3's
    header marks thresholds carried over from TypeScript unchecked on Python (A6).
  - A3 for TypeScript under v3: globs Python-only; p5 checked against p4 on hono (F18).
  - `module_of`: single-segment roots behave as before, so hono and every shipped config are
    unchanged.
  - N5 / ADR-0007, ADR-0014, ADR-0020: the judge sends toki's code to Anthropic; toki is
    public and cleared. Pin it in `experiments/target.py`.
  - ADR-0017 hash proof: `hash_min_nodes` counts named nodes, which are grammar-specific; S5
    checks it on Python.
  - N1 precision first: the experiment's rule is precision ≥ 80%, stated before the run.
  - `test_fragment_cases.py` frozen manifests (A3).

---

## S0 — Analysis and planning — `done`

## S1 — Shared tree-sitter base (F3, A3) — `done`

Branch: `refactor/tree-sitter-common`
Needs: none

Ask D1 first.

1. Verify F3 (read `adapters/ts_parser.py`).
2. Move the clearly generic parts (`_make`, node count, char and line index, the token loop)
   into `adapters/tree_sitter_common.py` as a plain move; no hooks designed ahead of S2.
   `ts_parser.py` keeps the TS tables and rules.
3. No behaviour change: `tests/test_ts_parser.py`, the frozen manifests and every test pass
   untouched; a one-off local script (scratchpad, not committed) dumps every unit of hono at
   its pinned commit before and after the move, and the dumps are equal. Add an
   import-linter entry if needed.
4. Update the pipeline reference's TypeScript parser section if it names moved helpers; rows
   in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

Size: ≈330 moved lines; if the diff counts over the limit, it is a pure move and says so.
User involvement: approve commit and merge.

✂ **Clear context.**

## S2 — Python parser adapter (F2, F4, A1) — `done`

Branch: `feat/python-parser`
Needs: S1

Ask D2, D3, D10 first.

1. Add `tree-sitter-python` to `pyproject.toml`; `uv sync`.
2. Write `adapters/py_parser.py` on the shared base, reshaping the base where Python needs it:
   units (decorated functions and classes start at the decorator; stub bodies), scopes,
   sub-blocks (incl. `else` of `for`/`while`/`try`, `elif`, `match`/`case`), statements,
   tokens and literal types (f-strings), node counts, docstrings (D10), exports (D2).
3. `tests/test_py_parser.py`, mirroring `test_ts_parser.py` rule by rule (F17).
4. Add "The Python parser" section to `docs/reference/diff-check-pipeline.md` beside the
   TypeScript one, and the adapters row; rows in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

Not wired yet: nothing calls it outside tests.
User involvement: approve commit and merge.

✂ **Clear context.**

## S3 — Serve both languages; status sees parseable files (F1, F7, F8, A2, A4) — `done`

Branch: `feat/multi-language-parser`
Needs: S2

1. `adapters/multi_parser.py`, building its parsers lazily; `make_parser()` returns it; tests with a mixed TS + Python repo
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

## S3b — Source roots of several segments (F9, D5) — `done`

Branch: `feat/multi-segment-source-roots`
Needs: none (files: `model/units.py`, `tests/test_model.py`, two references, backlog)

1. `module_of` (`src/toki/model/units.py:276`): a root may have several segments, matched
   from the top of the path; the longest matching root is skipped; single-segment roots as
   before. The PR #56 comment on D5 has a sketch.
2. Tests in `tests/test_model.py`: multi-segment roots, overlapping roots (`src` and
   `src/toki`), files directly in a root, the existing cases unchanged.
3. Docs: `docs/reference/diff-check-pipeline.md:73`, `:1721`; the `source_roots` row in
   `docs/reference/configuration.md:174`; narrow the backlog entry "Source roots below the
   top directory" (`docs/backlog.md:781`) to roots at any depth. Rows in `docs.md`, and a
   record line: a repository naming a multi-segment root gets different check modules.
4. `scripts/check` and the review, then propose commit and merge.

User involvement: approve commit and merge.

✂ **Clear context.**

## S4 — Config v3: Python globs and a language-neutral prompt (F5, F6, A5) — `done`

Branch: `feat/config-v3`
Needs: S3

Ask D4 first (D5 is decided).

1. Judge prompt p5 with no language name, in both judges if they share it; the p4 text stays
   for v1/v2. Add `p5` to `PROOF_TELLING_PROMPTS` (`model/config.py:87`).
2. `configs/v3.toml`: v2 + Python-only exclude globs (`**/migrations/**/*.py`, …) +
   `prompt_version = "p5"`, header citing where each value comes from; thresholds as v2's,
   each marked "carried over from TypeScript, not checked on Python" until S5b.
3. Tests: v3 loads; v1/v2 unchanged; prompt p5 has no language; a proven pair is told its
   proof under p5; v3's globs drop no `.ts` file that v2 keeps.
4. Configuration reference (the glob list, v3); rows in `docs.md`.
5. `scripts/check` and the review, then propose commit and merge.

User involvement: approve commit and merge.

✂ **Clear context.**

## S5a — Python experiment: target and dataset (F14, F15, A6) — `done`

Branch: `feat/python-experiment-dataset`
Needs: S4, S3b

Ask D6 first.

1. Pin toki in `experiments/target.py` at a commit after S4 and S3b, through a pushed tag or
   branch (`target.py` clones `--branch <tag>`; tag and push are stop points: ask). A target
   parameter in `runner.py` and `common.load_target_units` (hono stays the default);
   `common.under_roots` takes multi-segment roots, and toki's target uses
   `source_roots = ["src/toki"]`, so donors and hosts fall in different modules.
2. A Python partial-clone generator (port of `partial_clones.py` to Python node kinds), its
   tests; generate as many cases as it gives, up to 100, with `--seed 20261121`, and commit
   the dataset.
3. A free grammar comparison script: statements per function and named nodes per
   4-statement run, toki against hono, and the share of units each floor (5, 3, 30) cuts.
   Also a free glob check (D14): for each of v3's Python exclude globs, the files of toki
   (at the pinned commit) it drops, and any it drops that look like real source, logged in
   the experiment entry; v3's header cites it.
4. Commit the pre-registration: question, arms, the rule (precision ≥ 80%; highest 0.05 cut
   keeping every cosine-route hit), hits reported by route (hash or cosine), the threshold
   sweep's arm (hash proof off, or cosine-route hits only), that 30 judged cases is a sanity
   check and not a tuning, and frozen script hashes.
5. Experiments README for the new target; rows in `docs.md`.
6. `scripts/check` and the review, then propose commit and merge.

User involvement: approve commit and merge; approve the tag and push for the pin.

✂ **Clear context.**

## S5b — Python experiment: run and decide (F13, F15, A6) — `in progress`

Branch: `feat/python-experiment-run`
Needs: S5a

1. Retrieval-only screen on every case (free), and the grammar comparison. Then one judged
   run under v3 on a 30-case sample (≈1.5 h, the `claude` CLI; run it in the background).
   Then `threshold_sweep` on cached verdicts, hits by route.
2. A p4-vs-p5 check on hono pairs (`experiments/prompt_check.py` if it fits; check first),
   logged as its own entry (F18, A5).
3. Write the log entry (Question, Arms, Dataset snapshot, Config, Metrics, Decision) and its
   row in `experiments/logs/README.md`.
4. If the rule picks other values, ship them as a new config version (or v3 if v3 is not yet
   released) and cite the entries in its header; thresholds not tested stay marked "carried
   over from TypeScript". If precision misses the rule, or p5 differs from p4 beyond noise,
   stop and raise it with the user: that decides D7.
5. Rows in `docs.md`.
6. `scripts/check` and the review, then propose commit and merge.

User involvement: approve commit and merge; read the result before D7.

✂ **Clear context.**

## S6 — Set toki up on itself; close out (A7, A8) — `todo`

Branch: `feat/toki-on-toki`
Needs: S5b

Ask D7, D8 first.

1. If D7 says so, `DEFAULT_CONFIG = "v3"` and the docs that name v2 as the default; version
   bump.
2. `toki setup` here: `.toki/config.toml` (edit `source_roots` from the `["src"]` setup
   writes to `["src/toki"]`) and the toki section of `CLAUDE.md` (read the section against
   the Yotamake instructions before keeping it). Confirm repositories already set up keep v2.
3. Manual check (A7): `toki status` says ready with Python counted; plant a copy of a toki
   function in a scratch change, `toki check` reports it; undo the plant.
4. Close-out from `docs.md`: docs and site pages that say TypeScript only (F16), the record
   in `docs/records/`, backlog entries (Python module map F10, reimpl set, F12, F9 if left),
   remove or update the "Languages other than TypeScript" backlog entry; the definition of
   done if it earns a tick.
5. `scripts/check` and the review, then propose commit, version bump and merge.

User involvement: the manual check, approve commit, tag and merge; delete the folder.
