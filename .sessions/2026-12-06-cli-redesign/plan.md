# Plan

16 sessions after S0 (S2 split into S2a and S2b, D17). Clear context between them (marked ✂). Each session is one branch,
sized by `simple-session`, "Check the size" (about 400 changed lines or 15 files). Sizes
below are estimates from file sizes, not from a diff; a session that still passes the line
is split when it starts (record it in `decisions.md`).
Order: the ADRs first (they supersede ADR-0019, 0009 and 0013, so no code before them); then
the store schema (smallest, and the new build key belongs in the one schema); then storage
and on-demand indexing (everything above stands on it); then the command structure; then the
parts that hang off it (config, output, messages, answers, status, setup); docs last so they
describe the final state. Reference docs that own a change are updated in its session. Every
session leaves `main` working: each command still runs after its merge.

Status values: `todo`, `in progress`, `done`, `skipped`.

## Design

- **Style:** pipes and filters and hexagonal edges stay. Stages are untouched. `pipeline.py`
  stays the composition root and gains on-demand indexing. The commands split into everyday
  and low-level ones, like git: `cli.py` parses and prints; a commands module (name in D5)
  holds the order of steps of the everyday commands and calls `pipeline` functions for
  results, never `cli.main` (supersedes ADR-0019 D3).
- **Modules touched:**
  - `cli.py`: new subcommands, global `-C`/`--home`/`--json`/`--config`/`--main`/`--wait`,
    text renderers, exit codes, progress printer.
  - `review.py` → commands module (D5): `check`, `history`, `answer`, `status`, `setup`
    orchestration; no stdout scraping.
  - `adapters/review_home.py` → renamed (D5): home, repo key, per-repository lock (D13), run
    folders, snapshot, main-branch detection (origin/HEAD).
  - `pipeline.py`: functions take a repository root and home; build on demand under the lock,
    outside the check's time budget; a progress callback; "nothing to index" as a result.
  - `adapters/sqlite_store.py`: one schema, refuse others; build key gains the embedder's
    `identity` and an index-format number (D4).
  - `adapters/files.py`: `.toki/config.toml` discovery and `extends`.
  - `adapters/anthropic_key.py`, `adapters/claude_cli_judge.py`: error text with the fix.
  - `instructions.md`; `experiments/common.py`, `floor_search.py`, `floor_sweep.py`,
    `runner.py` (imports and calls); tests; docs.
- **Reused:** `review_home.locked`, `repo_key`, `default_home`, `snapshot`, `merge_base`;
  the shared/exclusive lock pattern of `adapters/faiss_index.py:113-205`;
  `pipeline.reusable_build`/`build_index`; `_Run.stage` as the progress hook;
  `load_config_named` and `config_from_mapping`; `sweep_file.py`'s pattern for `.toki/` files;
  the tally code for `history`.
- **New:** a progress callback type (a plain `Callable` passed from `cli.py` through the
  commands module into `pipeline`; stages never see it); text renderers in `cli.py`;
  `toki answer`, `status`, `setup`.
- **Lock (D13):** a check or sweep holds a shared lock on a build while it uses it; building
  takes an exclusive lock for that commit and key; pruning runs only when nobody else holds
  the lock, and otherwise skips. Checks run side by side; a sweep does not block them.
- **Boundaries and constraints at risk:**
  - ADR-0019, ADR-0013 and ADR-0009: superseded by ADR-0021 and ADR-0022 before any code
    (D12). ADR-0014 and ADR-0015 stand as written; if S1 finds they cannot, it supersedes
    them too.
  - Import layers (`cli > pipeline | review > adapters`): the commands module now imports
    `pipeline`; it still builds no adapter. The import-linter contract changes in S4a.
  - "Only `pipeline.py`, `cli.py`, `review.py` import adapters": the renamed commands module
    keeps that slot.
  - N6 fail open: on-demand indexing failures and lock timeouts still fail open for `check`,
    and `check` exits 0 after a valid command line (D1).
  - N4 one version per set of values: repository overrides follow D2, and runs record them.
  - N2 time budget: indexing is outside the check's budget (F12); ADR-0022 says so.
  - ADR-0014 (no private data in a working tree): the home stays outside the checked
    repository (D10); `.toki/config.toml` is config, not data. `toki setup` is the first
    command that writes in the target repository, only after a yes (D7).
  - N5: nothing new leaves the machine. ADR-0020 decision 3: a run by hand on a repository no
    Claude coding agent works on is outside the judge clearance, and the redesign makes hand
    runs the main path, so `setup`, `status` and the start guide say the judge sends code to
    Anthropic.
- **Callers already running `toki review`:** pasted instruction text names `toki review`
  and `--tally` and carries no version. A stub (D14) tells them what to run.

---

## S0 — Analysis and planning — `done`

## S1 — ADRs for the command line and for index builds (F1–F3, F5, F11–F14, F18) — `done`

Branch: `docs/adr-cli-redesign`
Needs: none

Ask D1–D5, D7 and D9–D13 first.

1. Re-read ADR-0009, 0013, 0014, 0015, 0019, 0020 and `docs/decisions/README.md` ("Supersede
   or amend").
2. Write ADR-0021 (the command line and home): the command split, the home and its location,
   the commands module calls pipeline, progress callback, text/`--json`, exit codes,
   repository config and version policy, what `setup` writes, the `review` stub. Supersedes
   ADR-0019, restating whatever of it still holds.
3. Write ADR-0022 (index builds): build key, on-demand builds outside the time budget, the
   lock and what it covers, store schema refusal. Supersedes ADR-0009 and ADR-0013 together,
   restating whatever of them still holds.
4. Word both so ADR-0014 and ADR-0015 stand. If either cannot, supersede it too, and say so
   in the report (S1 then likely passes the size line: split it, one ADR per session).
5. Move the superseded ADRs' rows in the README index; add the new ones.
6. Add a backlog note linking the effort, if the backlog wants one.
7. `scripts/check` and the review; propose commit and PR.

User involvement: approve the ADR text.

✂ **Clear context.**

## S2a — One store schema (F13; A14) — `done`

Split from S2 on 2026-12-06 (D17). Done on the mother branch: tasks 1 and 4 of the old S2,
and the store half of task 5.

1. Replace the migrations in `adapters/sqlite_store.py` with one CREATE script; bump
   `SCHEMA_VERSION`; refuse any other version with the A14 message; drop the always-NULL
   `windows` column and the `hash_only` fallback.
2. Rewrite `tests/test_store.py` migration tests to refusal tests.
3. Update the store sections of `architecture.md` and `diff-check-pipeline.md`.

✂ **Clear context.**

## S2b — Build key names the embedder and an index format (F2; ADR-0022 decision 4) — `todo`

Needs: S2a

1. Add the embedder `identity` and an index-format number to the build key (`find_build`,
   `reusable_build`, `_require_build`, `load`, `old_builds`, `IndexInfo`) and to the stored
   transform's key (`Store.put_transform`/`get_transform`, the fake store); bump
   `SCHEMA_VERSION` again for the new key columns.
2. Pruning also removes builds of another index format number (ADR-0022 decision 8).
3. An embedder identity `sweep` and an `index` reuse can get without loading a model
   (e.g. `pipeline.embedder_identity(config)` backed by adapter functions; the device is in
   the identity); test fixtures that swap `make_embedder` swap it too. `test_cli` checks
   that `index --if-missing` loads no model.
4. Update callers in `experiments/` (`runner.py`, `floor_search.py`, `floor_sweep.py`,
   `sweep.py`, `sweep_judge.py`, `align_grid.py`, `fragment_retrieval.py`) and the tests.
5. Update `architecture.md` (persisted state) and `diff-check-pipeline.md`.
6. `scripts/check`. If this still passes the size line, pause and split again.

✂ **Clear context.**

## S3a — One home and its lock (F1, F12; part of A3, A4) — `todo`

Branch: `refactor/one-home-lock`
Needs: S2b

Ask D10, D13 if still open.

1. Rename `adapters/review_home.py` (D5); home resolution per D10 (`--home`, `TOKI_HOME`,
   XDG, default) and its refusal.
2. The lock per D13: shared for users of a build, exclusive for building it, pruning only
   when free. Check that the store is safe for two checks writing at once; raise it if not.
3. Fix `experiments/common.py` imports (`default_home` at :80).
4. `review.py` uses the renamed module; its behaviour is unchanged.
5. Tests for the lock (shared holders side by side; exclusive waits; prune skips).
6. Update `architecture.md`; `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S3b — Indexes on demand (F2, F12; A2, A4) — `todo`

Branch: `feat/index-on-demand`
Needs: S3a

1. `pipeline.run_check`/`run_sweep` take a root and home, find or build the base index under
   the lock, outside the time budget; "nothing to index" becomes a result field.
2. Keep `main` working: `review.py` drops its own lock around its `index` and `check` calls
   (`review.py:116`; `flock` is per open file, so a second lock in one process waits on
   itself until `--wait` runs out); `cli.py`'s `index`/`check`/`sweep` keep `--data`, mapped
   onto the new signature, until S4c removes it.
3. `experiments/floor_sweep.py:82` (`run_index` with `args.data`) follows the new signature.
4. Tests: concurrent first builds build once (A4), sweep reuses check's build (A2).
5. Update `diff-check-pipeline.md`; the ADR-0013 backlog entries (:395).
6. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S4a — `toki check` replaces `review` (F3, F5; A1, part of A3) — `todo`

Branch: `feat/cli-check`
Needs: S3b

Ask D6, D14 first.

1. Commands module (D5) replaces `review.py`'s check path: calls pipeline functions, no
   `cli.main` scraping, no temp `--out` file. `toki check` (uncommitted work;
   `--commits A..B` for two commits).
2. The `review` stub (D14). `--tally` stays on the stub's side until S4b.
3. Import-linter contract update.
4. `instructions.md` names `toki check` (full rewrite waits for S8).
5. Rewrite the tests that pin the check path: `test_review.py` (check half), `test_cli.py`
   (`check`), `test_smoke.py`, `test_wheel.py` (`review --help`).
6. Manual check for A1: one `toki check` on a real repository with no prior run.
7. Update `diff-check-pipeline.md` (Composition §), `architecture.md`, CLAUDE.md
   Architecture.
8. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S4b — `toki history` (F3; part of A11) — `todo`

Branch: `feat/cli-history`
Needs: S4a

1. `toki history` from the tally code; remove `--tally`; skip unreadable old run folders,
   counting them in one line (D6); group runs by config version plus the override hash
   (D2).
2. Move `test_review_tally.py` to `history` tests; `test_wheel.py` (`--tally`).
3. Update `diff-check-pipeline.md`; `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S4c — Global options, main branch, exit codes, start guide (F4, F11; A3, A5, A10, A15) — `todo`

Branch: `feat/cli-global-options`
Needs: S4b

Ask D1 again if S1 changed it.

1. Global `-C`, `--home`, `--config`, `--main`, `--wait`, `--json` (flag only; renderers in
   S6). Remove `--data` and the positional repository from `index` and `sweep` (D11).
2. Main-branch detection from `origin/HEAD`, else local `main` or `master` (A5).
3. Exit codes per ADR-0021, listed in `--help`.
4. No-command start guide (says the judge sends code to Anthropic); help with examples and
   no ADR numbers.
5. Tests: `test_cli.py` rest, `test_sweep_pipeline.py:343,349`.
6. Update `diff-check-pipeline.md`; `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S5 — Repository config file (F14; A6) — `todo`

Branch: `feat/repo-config`
Needs: S4c. Files: `adapters/files.py`, `model/config.py`, `cli.py` (config option only),
commands module (`run.json`), tests, `docs/reference/configuration.md`,
`docs/guides/changing-the-configuration.md`.

Ask D2 if still open.

1. Discover `.toki/config.toml` at the repository root; `extends`; version policy per D2.
2. Record the overrides, or their hash, in `run.json` and the findings and sweep documents.
3. Errors name file, key, accepted values.
4. Tests; docs above.
5. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S6 — Readable output, `--json`, progress (F6, F9; A7, A8) — `todo`

Branch: `feat/cli-output-progress`
Needs: S4c. Files: `cli.py` renderers, `pipeline.py` progress calls, `adapters/hf_embedder.py`
(download notice), commands module, tests, `diff-check-pipeline.md`.

Ask D9 again if S1 changed it.

1. Text renderers for check, sweep, index, history; `--json` prints the document; outcome
   first in text and as `status` in JSON (D1); `NO_COLOR`.
2. Progress callback at model load, parse, embed batches, judge calls; printer on stderr when
   a terminal; the one plain first-build line off a terminal if D9 keeps it.
3. Tests; manual check for A8: one run on a terminal.
4. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S7 — Messages rewritten (F7, F8, F11; A9, A10) — `todo`

Branch: `fix/cli-messages`
Needs: S5, S6

1. List every user-visible message (findings F7, F8 and a fresh grep); rewrite each: what
   happened, what it means, the next step. Errors from adapters (API key, `claude` CLI, git)
   say how to fix them.
2. A test that holds the message list (A9). Show the user the list for review (A9's manual
   half).
3. Update troubleshooting text in the guides that quote messages, or mark `open` for S11a.
4. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S8 — `toki answer` (F10; A11) — `todo`

Branch: `feat/answer-command`
Needs: S4c. Files: commands module, `cli.py` (subcommand), `instructions.md`, tests,
`diff-check-pipeline.md`.

Ask D8 first.

1. `toki answer` writes a finding's answer into the answers file of the latest run that
   showed it (or a named run); `history` counts it. Text by default, `--json` (A7).
2. Rewrite `instructions.md` around `toki check` and `toki answer`.
3. Tests; docs.
4. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S9 — `toki status` (A12) — `todo`

Branch: `feat/status-command`
Needs: S5, S7

1. Gather: repository, main branch, config and source, home and builds, a refused store
   (D3), judge readiness and that the judge sends code to Anthropic, weights in cache,
   `source_roots` match; each problem with its fix. Text by default, `--json` (A7).
2. Tests with fakes; docs.
3. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S10 — `toki setup` (A13) — `todo`

Branch: `feat/setup-command`
Needs: S9, S8

Ask D7 again if S1 changed it.

1. Detect main branch and source folders; write `.toki/config.toml`; offer to add the
   instructions to `CLAUDE.md`/`AGENTS.md`, replacing a toki section already there; each
   write after a yes or `--yes`; with no terminal and no `--yes`, print what it would write;
   say the judge sends code to Anthropic; end by running the status checks. Text by
   default, `--json` (A7).
2. Tests; docs.
3. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S11a — Guides (F15; part of A16) — `todo`

Branch: `docs/cli-redesign-guides`
Needs: S1–S10

1. Rewrite `checking-a-diff.md`, `running-a-sweep.md`, `installing-toki.md` (first run),
   `upgrading-toki.md`.
2. Every `open` row in `docs.md` that names a guide.
3. `scripts/check`, review, propose commit and PR.

✂ **Clear context.**

## S11b — README, CLAUDE.md, close-out (F15, F19; A16) — `todo`

Branch: `docs/cli-redesign-close-out`
Needs: S11a

1. Root `README.md` Usage, `CLAUDE.md` overview, `docs/README.md` rows,
   `docs/definition-of-done.md:130-135`, `experiments/README.md` lines.
2. Work through `docs.md`: every `open` row; grep old names; record in `docs/records/`;
   backlog entries closed or updated (F19).
3. Ask whether to keep the `review` stub (D14); propose a version tag.
4. `scripts/check`, review, propose commit and PR; ask before deleting this folder.

✂ **Clear context.**
