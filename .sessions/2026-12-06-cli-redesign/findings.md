# Findings

Source of truth for why each task exists. Verify a cited line before editing it; code moves.
Gathered 2026-12-06 (S0) by three read-only agents; paths under `src/toki/` unless given.

## Command structure

**F1 — Two storage models (high).** `index`, `check`, `sweep` require `--data` and a
positional repo (`cli.py:162-174`); only `review` computes a home, repo key and lock
(`review.py:78-119`, `adapters/review_home.py:53-57,147-176,225-257`). A sweep cannot find
review's index without the user knowing the layout.

**F2 — Indexing is a separate manual step (high).** `check`/`sweep` raise `StageError` at
`load_index` when no build matches `(commit, config.version)` (`pipeline.py:480-509,648`);
messages tell the user to run `toki index --rev X`. Builds are keyed only by commit and config
version: no embedder or toki version (`pipeline.py:292-295`; ADR-0013 consequence (c)).

**F3 — Commands come in two styles (medium).** `review` defaults repo, base, config, home;
the others default nothing. `--tally` turns `review` into another command
(`review.py:466-492`). `--config` is defined twice with different normalisation
(`cli.py:170`, `review.py:471`); `DEFAULT_CONFIG` is defined in `review.py:47` and
re-exported by `cli.py:33`.

**F4 — Main branch is assumed, not detected (high).** Default `--main main`; `origin/HEAD` is
never read (`review_home.py:60-69`).

**F5 — Review drives the CLI by screen-scraping (high).** `review.py` calls `cli.main` in
process, discards stdout, treats any stderr as a warning, gets findings through a temp `--out`
file, and is handed exit code 3 as an argument (`review.py:13-16,218-249`, `cli.py:45-46`).
Fixed by ADR-0019 D3 ("builds no adapter"). Blocks structured results and progress output.

## Output and messages

**F6 — Output is JSON for machines by default (high).** `index`, `check`, `sweep` print JSON on
stdout (`cli.py:77,91,104`); review prints text only, with no `--json`. Diagnostics all on
stderr.

**F7 — Messages use internal terms and give no next step (high).** Examples:
"nothing to index: pipeline: no unit at X passes the F4 filter" (`cli.py:67`,
`pipeline.py:224`); "failed open at {stage}: {error_type}: {message}" with doubled prefixes
(`cli.py:88`, `review.py:445`); "rebuild it with `toki index` without `--if-missing`", a step
that cannot be run as written (`review.py:137`); "noise filter" (`review.py:144`);
"sweep_judge_budget", "the store's failure events (step judge) say why" (`cli.py:116-137`);
"time budget of N s ran out before {stage}" (`pipeline.py:90`). Help strings cite ADR numbers
(`cli.py:182,192,201`).

**F8 — The likeliest first-run failures say what, not how to fix (high).** Missing
`ANTHROPIC_API_KEY` (`adapters/anthropic_key.py:22`); no `claude` on PATH
(`adapters/claude_cli_judge.py:47`); raw git stderr outside a repository
(`review_home.py:134`).

**F9 — No progress during long waits (medium).** No logging or progress hook anywhere. Long
steps: model download/load (`adapters/hf_embedder.py:148-155`; HF bars off when stderr is not
a TTY, and review captures stderr), parsing (`pipeline.py:305-315`), embedding
(`pipeline.py:225-226`, batched in `hf_embedder.py:207-208`), judge calls
(`pipeline.py:605-607,727-739`). `_Run.stage` (`pipeline.py:548-553`) is a natural hook.

**F10 — Recording answers means hand-editing JSON (medium).** `_RECORD` (`review.py:259-264`)
and `instructions.md:44-51` tell the reader to edit `answers.json`; no command records them;
the full path is not repeated. `saved_names` omits `snapshot.patch` (`review_home.py:217`).

**F11 — Exit codes are inconsistent (medium).** No command: help on stderr, exit 0
(`cli.py:42-44`). `check` always 0, even failed open; `review` always 0; `sweep` 1 on setup
error or all judge calls failed; bad config 2 except under review, which fails open
(`cli.py:9-18`; ADR-0019 amendment).

## Storage and config

**F12 — On-demand indexing makes every check a writer (medium).** Only review holds a lock
around index+check; the pipeline has only the FAISS lock, so two first builds of a commit both
build and a plain `index` can prune a running check's build (`adapters/faiss_index.py:113-187`;
ADR-0013 (b)). `run_check`'s time budget starts before adapters are built, so a base index
inside it would exhaust `time_budget_s` (`pipeline.py:826-832`); `check` never raises, so
"nothing to index" must become a result, not an exit code.

**F13 — In-place store schema upgrades (low).** `SCHEMA_VERSION = 5`, four migrations, ~120
lines (`adapters/sqlite_store.py:51-167,399-425`) plus tests (`tests/test_store.py:171,
~396-512`). With no compatibility needed: one CREATE script and refuse any other version.
Deleting a store loses the verdict cache, vector cache, transforms and event log; the
refusal must say so.

**F14 — No repository config discovery (medium).** `load_config_named` takes a shipped name or
a path (`adapters/files.py:46-73`); `config_from_mapping` rejects unknown keys and requires
`version` (`model/config.py:203-224`), so no `extends`. A repo override under an inherited
`version` breaks N4 (one version per set of values: build, transform and verdict-cache keys)
unless the version is derived or only index-neutral keys may be overridden. `source_roots`
does not affect the index, but it does change output: the module map and sweep notes
(`pipeline.py:399,407,540`), which units the sweep looks at (`stages/group.py:59`) and the
order of hash-pair candidates in stage 4 (`stages/search.py:361`). So an override under one
version changes check and sweep output, and runs must record it (D2).

## Callers and docs

**F15 — Wide doc footprint (medium).** CLI owned by `docs/reference/diff-check-pipeline.md`
(Composition §, ~:629-800; findings schema :1191-1272; key files :1480-1490); persisted state
by `docs/reference/architecture.md:147-170`. Guides to rewrite: `checking-a-diff.md` (whole),
`upgrading-toki.md` (whole, built on `--data`), `running-a-sweep.md`, `installing-toki.md`
first run, `changing-the-configuration.md`; `configuration.md`; root `README.md` Usage;
`CLAUDE.md` overview and Architecture; `docs/README.md` rows; `docs/definition-of-done.md:130-135`;
`experiments/README.md:364,373,937`; `src/toki/instructions.md` (whole).

**F16 — Tests pin exact strings (medium).** `tests/test_cli.py` (20 tests, exit codes, JSON
keys), `tests/test_review.py` (37 tests, ~60 exact-output asserts), `tests/test_review_tally.py`
(11), `tests/test_wheel.py` (runs `review --help`, `review --tally`), `tests/test_smoke.py`,
`tests/test_sweep_pipeline.py:343,349`.

**F17 — experiments/ depends on review_home and pipeline signatures (low).**
`experiments/common.py:20-21` imports `default_home` and `repo_key` (used at :80).
`experiments/runner.py:342` and `floor_search.py:40,312` call `reusable_build`;
`floor_sweep.py:82` calls `run_index` with `args.data`. No runner calls the CLI; they call
pipeline functions and use `to_dict()` documents.

**F18 — ADRs to supersede or amend (high: must come first).** ADR-0019 D1–D3 and its
amendment (review a subcommand with `--tally`; runs index/check through a callable; fails open
on bad config); ADR-0013 (opt-in `--if-missing` reuse); ADR-0015 D1/D3 (`sweep --rev` over a
built index; setup errors); ADR-0009 (build-scoped index per data dir, error wording);
ADR-0014 D4 (private output under review's home). Report-only (ADR-0015) and fail-open (N6)
stand. `docs/decisions/README.md` ("Supersede or amend") forbids a third amendment or one
that replaces a numbered decision: ADR-0009, 0014 and 0015 have two amendments each, and
ADR-0013 D4–D5 and ADR-0015 D1 would be replaced. Hence D12.

**F19 — Related backlog entries.** `docs/backlog.md`: :48 (review counts stderr as warnings,
fixed by F5), :395 (two first builds both build, F12), :415 (base with no indexable function
not checked), :448 (`--home` inside toki's tree), :1465 (instruction text unversioned),
:1506-1567 (review's small gaps), :1568 (instruction text kept in step by hand). Close or
update them as sessions resolve them.

**F20 — Callers already running `toki review` (medium).** The install guide installs from
`main` unpinned, and the instruction text pasted into a repository names `toki review` and
`--tally` with no version (backlog :1465). After `review` goes, those sessions get an
argparse error. Hence D14.

**F21 — Hand runs and the judge clearance (medium).** ADR-0020 decision 3 clears the judge
for repositories a Claude coding agent works on; a run by hand on any other repository is not
cleared. The redesign makes a hand run the main path for newcomers, so `setup`, `status` and
the start guide say the judge sends code to Anthropic (A12, A13, A15).
