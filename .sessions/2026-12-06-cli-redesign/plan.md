# Plan

11 sessions after S0. Clear context between them (marked ✂). Each session is one branch,
sized by `simple-session`, "Check the size".
Order: the ADR first (it supersedes ADR-0019 and amends others, so no code before it); then
the store deletion (smallest, and the new build key belongs in the one schema); then storage
and on-demand indexing (everything above stands on it); then the command structure; then the
parts that hang off it (config, output, messages, answers, status, setup); docs last so they
describe the final state. Reference docs that own a change are updated in its session.

Status values: `todo`, `in progress`, `done`, `skipped`.

## Design

- **Style:** pipes and filters and hexagonal edges stay. Stages are untouched. `pipeline.py`
  stays the composition root and gains on-demand indexing. The commands split into everyday
  (porcelain) and low-level (plumbing), like git: `cli.py` parses and prints; a porcelain
  module holds the order of steps of the everyday commands and calls `pipeline` functions
  for results, never `cli.main` (supersedes ADR-0019 D3).
- **Modules touched:**
  - `cli.py`: new subcommands, global `-C`/`--home`/`--json`/`--config`, text renderers,
    exit codes, progress printer.
  - `review.py` → porcelain module (name in D5): `check`, `history`, `answer`, `status`,
    `setup` orchestration; no stdout scraping.
  - `adapters/review_home.py` → renamed (D5): home, repo key, per-repo lock, run folders,
    snapshot, main-branch detection (origin/HEAD).
  - `pipeline.py`: functions take a repository root and home; build on demand under the lock,
    outside the check's time budget; a progress callback; "nothing to index" as a result.
  - `adapters/sqlite_store.py`: one schema, refuse others; build key gains the embedder's
    identity and an index-format number (D4).
  - `adapters/files.py`: `.toki/config.toml` discovery and `extends`.
  - `adapters/anthropic_key.py`, `adapters/claude_cli_judge.py`: error text with the fix.
  - `instructions.md`, `experiments/common.py` (import path), tests, docs.
- **Reused:** `review_home.locked`, `repo_key`, `default_home`, `snapshot`, `merge_base`;
  `pipeline.reusable_build`/`build_index`; `_Run.stage` as the progress hook;
  `load_config_named` and `config_from_mapping`; `sweep_file.py`'s pattern for `.toki/` files;
  the tally code for `history`.
- **New:** a progress callback type (a plain `Callable` passed from `cli.py` through the
  porcelain into `pipeline`; stages never see it); text renderers in `cli.py`; `toki answer`,
  `status`, `setup`.
- **Boundaries and constraints at risk:**
  - ADR-0019 D1–D3 and amendment, ADR-0013, ADR-0015 D1/D3, ADR-0009, ADR-0014 D4: superseded
    or amended by the S1 ADR before any code.
  - Import layers (`cli > pipeline | review > adapters`): the porcelain now imports
    `pipeline`; it still builds no adapter. The import-linter contract changes in S4.
  - "Only `pipeline.py`, `cli.py`, `review.py` import adapters": the renamed porcelain module
    keeps that slot.
  - N6 fail open: on-demand indexing failures and lock timeouts still fail open for `check`;
    the exit code (D1) is not a block.
  - N4 one version per set of values: repository overrides follow D2.
  - N2 time budget: indexing is outside the check's budget (F12); the ADR says so.
  - ADR-0014 (no private data in a working tree): the home stays outside every repository;
    `.toki/config.toml` is config, not data. `toki setup` is the first command that writes in
    the target repository, only after a yes (D7).
  - N5: nothing new leaves the machine.

---

## S0 — Analysis and planning — `in progress` (plan written; awaiting the user's approval)

## S1 — ADR for the new command line (F1–F3, F5, F11–F14, F18) — `todo`

Branch: `docs/adr-cli-redesign`
Needs: none

Ask D1–D5, D10 first.

1. Re-read ADR-0009, 0013, 0014, 0015, 0019 and `docs/decisions/README.md`.
2. Write ADR-0021 (Proposed→Accepted on the user's yes): the command split, one home and
   lock, on-demand indexing, porcelain calls pipeline, progress callback, text/`--json`,
   exit codes, repository config and version policy, store schema refusal, build key. Mark
   what it supersedes and amends; add amendment notes to the amended ADRs as the decisions
   README allows; update the README index.
3. Add a backlog note linking the effort, if the backlog wants one.
4. `scripts/check` and the review; propose commit and PR.

User involvement: approve the ADR text.

✂ **Clear context.**

## S2 — One store schema; build key names the embedder (F13, F2; A14) — `todo`

Branch: `refactor/store-one-schema`
Needs: S1

Ask D3, D4 first if still open.

1. Replace the migrations in `adapters/sqlite_store.py` with one CREATE script; refuse any
   other version with the A14 message; drop the always-NULL `windows` column and the
   `hash_only` fallback if nothing reads them.
2. Add the embedder identity and index-format number to the build key (`find_build`,
   `reusable_build`, `IndexInfo`).
3. Rewrite `tests/test_store.py` migration tests to refusal tests.
4. Update `docs/reference/architecture.md` (persisted state) and `diff-check-pipeline.md`.
5. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S3 — One home, per-repo lock, indexes on demand (F1, F2, F12; A2–A4) — `todo`

Branch: `feat/one-home-index-on-demand`
Needs: S2

Ask D10 if still open.

1. Rename `adapters/review_home.py` (D5); honour `XDG_DATA_HOME`; move the lock so every
   writer of a home takes it.
2. `pipeline.run_check`/`run_sweep` take a root and home, find or build the base index under
   the lock, outside the time budget; "nothing to index" becomes a result field.
3. Fix `experiments/common.py` imports.
4. Tests: concurrent first builds (A4), sweep reuses check's build (A2).
5. Update `architecture.md`, `diff-check-pipeline.md`; ADR-0013 backlog entries (:395).
6. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S4 — New command structure (F3–F5, F11; A1, A3, A5, A10, A15) — `todo`

Branch: `feat/cli-commands`
Needs: S3

Ask D1 (if changed by S1), D6 first.

1. `cli.py`: subcommands `check` (`--commits A..B`), `sweep`, `history`, `index`,
   `instructions`; global `-C`, `--home`, `--config`, `--main`, `--json` (flag only here;
   renderers in S6); exit codes per the ADR; no-command start guide; help with examples and
   no ADR numbers. Remove `review`, `--tally`, `--data` (except `index --data` if the ADR
   keeps it for harnesses).
2. Porcelain module replaces `review.py`: calls pipeline functions, no `cli.main` scraping.
3. Main-branch detection from `origin/HEAD` (A5).
4. Import-linter contract update.
5. `instructions.md` updated to the new commands (full rewrite waits for S8).
6. Rewrite `tests/test_cli.py`, `test_review.py`, `test_review_tally.py`, `test_wheel.py`,
   `test_smoke.py`, `test_sweep_pipeline.py` calls.
7. Update `diff-check-pipeline.md` (Composition §), `architecture.md`, CLAUDE.md Architecture.
8. `scripts/check`, review, propose commit and PR.

This is the largest session; if the estimate passes the size line, split the test rewrite
into S4b (record in `decisions.md`).

✂ **Clear context.**

## S5 — Repository config file (F14; A6) — `todo`

Branch: `feat/repo-config`
Needs: S4. Files: `adapters/files.py`, `model/config.py`, `cli.py` (config option only),
tests, `docs/reference/configuration.md`, `docs/guides/changing-the-configuration.md`.

Ask D2 if still open.

1. Discover `.toki/config.toml` at the repository root; `extends`; version policy per D2.
2. Errors name file, key, accepted values.
3. Tests; docs above.
4. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S6 — Readable output, `--json`, progress (F6, F9; A7, A8) — `todo`

Branch: `feat/cli-output-progress`
Needs: S4. Files: `cli.py` renderers, `pipeline.py` progress calls, `adapters/hf_embedder.py`
(download notice), porcelain, tests, `diff-check-pipeline.md`.

Ask D9 first.

1. Text renderers for check, sweep, index, history; `--json` prints the document.
2. Progress callback at model load, parse, embed batches, judge calls; printer on stderr when
   a terminal.
3. Tests; docs.
4. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S7 — Messages rewritten (F7, F8, F11; A9, A10) — `todo`

Branch: `fix/cli-messages`
Needs: S5, S6

1. List every user-visible message (findings F7, F8 and a fresh grep); rewrite each: what
   happened, what it means, the next step. Errors from adapters (API key, `claude` CLI, git)
   say how to fix them.
2. A test that holds the message list (A9).
3. Update troubleshooting text in the guides that quote messages, or mark `open` for S11.
4. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S8 — `toki answer` (F10; A11) — `todo`

Branch: `feat/answer-command`
Needs: S4. Files: porcelain, `cli.py` (subcommand), `instructions.md`, tests,
`diff-check-pipeline.md`.

Ask D8 first.

1. `toki answer` writes a finding's answer into the run's answers file; `history` counts it.
2. Rewrite `instructions.md` around `toki check` and `toki answer`.
3. Tests; docs.
4. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S9 — `toki status` (A12) — `todo`

Branch: `feat/status-command`
Needs: S5, S7

1. Gather: repository, main branch, config and source, home and builds, judge readiness,
   weights in cache, `source_roots` match; each problem with its fix.
2. Tests with fakes; docs.
3. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S10 — `toki setup` (A13) — `todo`

Branch: `feat/setup-command`
Needs: S9, S8

Ask D7 first.

1. Detect main branch and source folders; write `.toki/config.toml`; offer to add the
   instructions to `CLAUDE.md`/`AGENTS.md`; each write after a yes or `--yes`; ends by running
   the status checks.
2. Tests; docs.
3. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S11 — Guides, README, CLAUDE.md, close-out (F15, F19; A16) — `todo`

Branch: `docs/cli-redesign-guides`
Needs: S1–S10

1. Rewrite `checking-a-diff.md`, `running-a-sweep.md`, `installing-toki.md` (first run),
   `upgrading-toki.md`, root `README.md` Usage, `CLAUDE.md` overview, `docs/README.md` rows,
   `definition-of-done.md:130-135`, `experiments/README.md` lines.
2. Work through `docs.md`: every `open` row; grep old names; record in `docs/records/`;
   backlog entries closed or updated (F19).
3. `scripts/check`, review, propose commit and PR; ask before deleting this folder.

✂ **Clear context.**
