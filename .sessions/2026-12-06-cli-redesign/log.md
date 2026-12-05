# Log

## 2026-12-06 — S0: analysis and planning

- Three read-only agents covered the CLI and messages, the pipeline and storage, and the
  docs, tests and callers. Findings F1–F19 in `findings.md`.
- User decided: no backward compatibility; add `toki answer`; include `toki setup`.
- Wrote `spec.md` (A1–A16), `plan.md` (Design; S1–S11) and `decisions.md` (D1–D10).
- Moved the folder from `.scratchpad/` to `.sessions/` (committed setup, D0d) and opened a PR
  for the plan, at the user's request. Not yet approved; autopilot not started.
- Next: S1 (the ADRs), after the user approves the spec and plan.

## 2026-12-06 — S0: plan revised after the PR #50 review

- Addressed the broad review, the decision recommendations and ten line comments on PR #50.
- S1 now writes two ADRs that supersede ADR-0019, 0009 and 0013 (D12) instead of amending
  ADRs that already have two amendments.
- Split S3 into S3a (home and lock) and S3b (on-demand builds; review drops its own lock so
  `main` keeps working); split S4 into S4a (`check`), S4b (`history`), S4c (global options);
  split S11 into S11a (guides) and S11b (close-out). 15 sessions after S0.
- Lock semantics stated (D13); `--data` dropped everywhere (D11); `review` stub for existing
  callers (D14); D7 and D9 moved to S1; recommendations for D1–D5, D7–D10 revised.
- Spec marked proposed; criteria point at their open decisions; manual checks for A1, A8 and
  A9 given sessions; A7 named in S8–S10; the judge clearance note (F21) added to A12, A13, A15.
- Findings corrected (F3, F6, F14, F15, F17, F18) and F20, F21 added.
- Still awaiting the user's approval of the spec and plan; autopilot not started.

## 2026-12-06 — S1: ADRs for the command line and index builds (autopilot)

- Autopilot started on the user's approval; mother branch `feat/cli-redesign`. D1–D5, D7,
  D9–D13 taken as recommended (`assumed`).
- Wrote ADR-0021 (command line, home, `commands.py`, output, exit codes, repository config,
  `setup`, N5), superseding ADR-0019, and ADR-0022 (build key, on-demand builds outside the
  time budget, shared/exclusive lock, pruning, one store schema), superseding ADR-0009 and
  ADR-0013. ADR-0014 and ADR-0015 stand as written. Index in `docs/decisions/README.md`
  updated.
- Choices the plan did not spell out, made in the ADRs: `toki index --rebuild` replaces
  plain `index` always rebuilding (`--if-missing` removed); pruning also drops builds of an
  older index format number; a repository config's own `version` may not equal a shipped
  config's; ADR-0021 counts its ADR-0001 amendment as carrying ADR-0019's forward (still
  the second amendment).
- No backlog note: the backlog leaves out in-flight branches.
- Checks: `PASS docs` (docs-only). Review: fit read only (docs-only branch); nothing had
  outgrown its doc, nothing moved.
- Diff: 6 doc files, about 395 changed lines (11 files with the session folder).
- For S2: build key now includes embedder identity and format number (ADR-0022 decision 4);
  the store refusal message wording is in decision 11.

## 2026-12-06 — S2: paused on size (autopilot)

- The session agent returned `PAUSE: size`: the build key alone touches about 25 files
  (`Store` transform calls, `IndexInfo`, `pipeline`, both embedders, 7 experiments, about
  10 tests), and `sweep`/`index` reuse need the embedder identity without loading a model.
- Done in the working tree, as proposed S2a: one store schema (`SCHEMA_VERSION = 6`, no
  migrations), refusal of any other version with the delete message (A14), `builds.windows`
  and the `hash_only` fallback removed; tests and the two reference docs updated.
  `scripts/check`: all six PASS.
- Waiting for the user's yes to the split (D17). Review of S2a's diff runs meanwhile; no
  commit until the answer.
- Review of S2a (not committed): `/simplify` merged the two `tables` checks in `_open` into
  one if/elif and inlined a one-use test helper; left alone the window-file handling in
  `faiss_index.py` (old build folders can outlive a deleted store). `/code-review` low:
  none. Design read: no conflicts. Notes for the record: dropping `builds.windows` goes
  beyond ADR-0016's "left in the schema" consequence, made harmless by the schema bump;
  the guides that still describe in-place upgrades are the `open` S11a row in `docs.md`.
  `scripts/check` again: all six PASS.
- The user said yes to the split (D17). S2a committed locally (not pushed, D16); S2b added
  to `plan.md`, and S3a now needs S2b.

## 2026-12-06 — S2b: build key names the embedder and an index format (autopilot)

- `BuildKey` (config version, embedder identity, `INDEX_FORMAT = 1`) in `model/records.py`;
  `IndexInfo.key` replaces `config_version`; `put_transform`/`get_transform` take the key;
  store schema 7 (`builds` and `transforms` gain `embedder` and `index_format`). Pruning
  drops builds of another format. `identity_of` in both embedders and
  `pipeline.embedder_identity(config)` give the identity without loading a model;
  `pipeline.build_key(config, identity=None)` is the one key constructor; `sweep` takes
  `key=`. Seven experiments and the tests follow.
- Manual check (session agent): on a scratch repository with the real model on CUDA,
  `toki index` built and `--if-missing` reused that build under the same key.
- Review: `/simplify` (four angles) and the design read agreed on five fixes, all applied:
  one embedder dispatch (`_embedder_adapter`) shared by `make_embedder` and
  `embedder_identity`; `build_key` at all 11 sites; `sweep(key=)`; a `fake_embedder`
  fixture in `tests/conftest.py`; the missing-build hint lists each build's embedder.
  Left: `sweep` and an `index --if-missing` reuse now import torch to find the device
  (about 1–3 s; the device is in the key by ADR-0022 decision 4). `/code-review` low: none.
- Checks: all six PASS. Diff: 31 files, +442/−206 (about 650 changed lines), past the size
  line; mostly call sites and tests, kept as one session since the key change cannot ship
  in halves.

## 2026-12-06 — S3a: one home and its lock (autopilot)

- `adapters/review_home.py` → `adapters/home.py` (D5), `ReviewError` → `StepError`.
  `default_home()`: `TOKI_HOME`, else absolute `$XDG_DATA_HOME/toki`, else
  `~/.local/share/toki`; `home_for(flag, root)` refuses a home inside the repository checked
  or toki's own checkout (D10). Lock: `locked(..., shared=)`, `key_lock` for the per-key
  build lock, `try_locked` (one non-blocking exclusive try, for pruning). `review.py` uses
  `home_for`; otherwise unchanged (still exclusive).
- Store: a real first-open race (two processes setting WAL on a new store failed about 1 in
  20 with "database is locked") fixed: `_wal` returns at once when WAL is already set and
  retries only the first setting; busy timeout 30 s.
- Review: `/simplify` and the design read: `Held.alone()` (released and re-took the lock;
  its `finally` could fail a finished command) replaced by `try_locked`; `Held` removed;
  `home_for` guard simplified; lock tests wait on an event, and the review's two lock tests
  moved to `tests/test_home.py`; stale ADR-0019 citations in CLAUDE.md and
  `architecture.md` and the `experiments/sweep.py` home note fixed. Left for later, as
  `open` rows in `docs.md`: a refused home exits 0 in `review` (S4c); two lock protocols
  for "prune when alone", the repo lock and FAISS's own (S3b); `_BUSY_S = 30` inside a
  check's budget (S3b). `/code-review` low: none (its note on `experiments/` and a relative
  `TOKI_HOME` is covered by `private_path`'s refusal).
- Checks: all six PASS.

## 2026-12-06 — S3b: indexes on demand (autopilot)

- `pipeline.using_build`: shared `<data>/lock` while a build is used; when none is published
  (or `rebuild`), the key's lock exclusive and a second look before building; after the
  shared hold, prune only if `home.try_locked` finds nobody, then clear key locks.
  `run_check`/`run_sweep` build their base on demand; the check's clock starts after it;
  a failed build fails open at `index`, a lock timeout at `lock`; nothing to index is an
  outcome (`status: not_checked`; an empty sweep). `run_index` reuses by default
  (`rebuild=`); plain `toki index` still rebuilds and `--if-missing` stays until S4c.
  `--wait` on `index`/`check`/`sweep`; `review.py` takes no lock of its own.
- Tests for A1, A2, A4 (two first builds build once), lock timeout, build outside budget,
  nothing to index.
- Review: `/simplify` and the design read; fixes applied: one `_build_of` (check reuses its
  embedder), `BaseBuild.info` (no second lookup), `--wait` defined once
  (`home.seconds`, `review.add_wait_argument`), latency splits `lookup` and `lock`,
  `CheckResult.status`, deterministic tests (fake clock for the budget; an event proves
  the second build waited; `counted_builds` fixture in `conftest.py`). Left, by choice:
  `review` still runs `index` before `check` (S4a replaces it); FAISS keeps its own lock
  beside the repository lock (experiments and tests call `build_index` without the
  repository lock); `build_index(prune=True)` default means experiments prune without the
  lock (their own data directories; harmless, but outside ADR-0022 d8's letter: a backlog
  candidate for S11b). `/code-review` low: none.
- Waiting notes from `index` show inside `review`'s warning lines (S4a fixes this).
- Checks: all six PASS.

## 2026-12-06 — S4a: `toki check` replaces `review` (autopilot)

- D6 and D14 taken as recommended (`assumed`).
- `review.py` → `commands.py`: `CheckRequest`, `check()` (never raises), `tally_report()`;
  calls `pipeline.run_check` directly (no `cli.main` capture, no temp findings file, no
  separate `index` step). `toki check [-C] [--commits A..B] [--main] [--home] [--config]
  [--wait]` exits 0 after a valid command line; a bad config fails open at `config`. Hidden
  `review` stub prints what replaced it and exits 2 (`review --tally` works until S4b). Old
  `check <repo> --base --head --data --out` removed (no callers outside tests). Import
  layers `cli > commands > pipeline > adapters | stages > ports > model`.
  `instructions.md` names `toki check`.
- Manual check for A1 (session agent): throwaway repository with made-up TypeScript, fresh
  `TOKI_HOME`, real v2 (Qwen, `claude` CLI judge): `toki check` with no options built the
  base, printed one `reuse_existing` finding, saved the run; 11 s, exit 0.
- Review: `/simplify` and the design read (no conflicts); fixes applied: `commit_of`
  comment pointing at `GitRepo.resolve` and `main_ref` through it; `head_commit` removed;
  findings serialised once; `files_at` only when `source_roots` is set; `_run_check`
  inlined; `tally_report` config error simplified; a stale test key. Skipped: moving config
  loading into `commands.py` (against ADR-0021 d8); trimming the stub's unused options (old
  command lines should get the "replaced" message, not an argparse error). Left for later:
  `--tally` reads the config version itself (S4b removes it); the `load_index` hint names
  `toki index --data` (S4c). `/code-review` low: none.
- Checks: all six PASS. Diff: 20 files, about 1,140 changed lines (half removals), past the
  size line; kept as one session since the switch from `review` to `check` does not ship in
  halves.

## 2026-12-06 — S4b: `toki history` (autopilot)

- `commands.history(repo, config, home_flag)` replaces `tally_report`: takes the one
  `Config` from `cli.py` (the last config read outside `cli.py` is gone, ADR-0021 d8);
  counts one config's runs, names other configs' runs in one line; unreadable run folders
  skipped and counted in one `skipped:` line (D6). `toki history [-C] [--home] [--config]`:
  a bad config exits 2, a failure exits 1. The hidden `review` runs nothing and exits 2.
  `files.config_version_named` removed. `instructions.md` names `toki history`.
  Grouping is by config version only; `_group_of_run`/`_group_of_config` are the seam S5
  adds the override hash to (`open` row in `docs.md`).
- Behaviour change: a config that is otherwise invalid now makes `history` exit 2, where
  `--tally` counted its runs and failed open; only `check` is report-only (ADR-0021 d7).
- Review: `/simplify` (reuse, simplification, efficiency+altitude) and the design read;
  fixed: the dead `command` parameter of `commands._failure`; `toki history` added to the
  `cli.py` row in `architecture.md`. Kept: the `Group` seam (S5 uses it next); the split
  between "no readable config" and "skipped" (changing it changes the report).
  `/code-review` low found one real bug, fixed with a test: `_history` let an `OSError`
  from reading the runs reach the user as a traceback; it now prints one line and exits 1.
- Checks: all six PASS. Diff: 10 files, about 380 changed lines.

## 2026-12-06 — S4c: global options, main branch, exit codes, start guide (autopilot)

- `-C`, `--home`, `--config`, `--main`, `--wait`, `--json` are global options, defined once,
  accepted before or after the command (`--json` is a flag only until S6). `index` and
  `sweep` lose `--data` and the repository argument; `--rev` defaults to `HEAD`;
  `index --rebuild` replaces `--if-missing`. Main branch: `origin/HEAD`'s, else `main`,
  else `master` (local before origin's); `--main` overrides. Exit codes per ADR-0021 d7:
  nothing to index exits 0 (exit 3 gone); a refused home exits 2 for every command
  (`HomeError`). `toki` alone prints a start guide (says `check` and `sweep` send code to
  Anthropic); every `--help` ends with examples and exit codes, no ADR numbers. Covers A3,
  A5, A10, A15 by tests.
- Review: `/simplify` (two reviewers: reuse+simplification, efficiency+altitude) and the
  design read. Fixes applied: `home.repo_home_for` (one place for root and own home;
  `commands.data_dir` and `home.runs_dir` gone); `cli._run` maps `HomeError`→2 and
  `StepError`→1, a bad config goes straight to `_check`; `command(exclude=, exits=)`;
  `--json` help says what is true now; `main_ref` uses one `git for-each-ref`; the rebuild
  hint's argv as one literal. The design read raised one ADR tension: a refused home from
  `TOKI_HOME` makes `check` exit 2 (d2) though the command line is valid (d7). Asked the
  user: exit 2 either way, as built (D18). Soft point left: a wrong `-C` exits 1, not 2.
  `/code-review` low: none (its diff was truncated in `cli.py`; I read the parser code
  myself: no defect).
- Checks: all six PASS. Diff: 15 files, about 775 changed lines before the fixes; past the
  size line, a third tests and much of it the rewritten command-line reference.

## 2026-12-06 — S5: repository config file (autopilot)

- `.toki/config.toml` at the repository root is used when `--config` is not given, else
  v2. It names a shipped config with `extends`; with no `version` of its own it may set
  only `OVERRIDABLE_KEYS` (`source_roots`, `judge_backend`, `time_budget_s`,
  `sweep_judge_budget`; D2); with one, any key, and the version must not be a shipped
  config's. A file without `extends` may not take a shipped version unless it is an exact
  copy. One pure `model.resolve_config` holds the rule. Overrides (keys that differ) are
  recorded in `run.json`, the findings document and the sweep report
  (`config_overrides`, through the results' `to_dict(overrides)`); `history` groups runs
  by version and `overrides_id`. Errors name the file, the key and what is accepted.
  `files.read_config` replaces `load_config_named`; `LoadedConfig` carries source and
  overrides. Covers A6 by tests.
- Review: the design read traced the four overridable keys through `build_index`, the
  stages, `verdict_cache_version` and transforms: none can make a reused build or cached
  verdict wrong. It found one real gap, fixed: a file without `extends` could carry a
  shipped version with other values and reuse that version's builds and verdicts.
  `/simplify` (two rounds; the commit gate asked for the skill itself to run) fixes:
  overrides through `to_dict`; `resolve_config` as the one place for the version rule;
  `_from_data`, `_convert` simplified; message tests read files directly; a `root`
  parameter threaded through three signatures to save one git call was added and then
  reverted. Noted: `check` reads the config from the working tree, not from the snapshot
  it checks. `/code-review` low (twice): none.
- Checks: all six PASS.

## 2026-12-06 — S6: paused on size (autopilot)

- The session agent returned `PAUSE: size` with the work finished (about 1,000 changed
  lines). The user chose one commit, reviewed whole (D19).

## 2026-12-06 — S6: readable output, `--json`, progress (autopilot)

- Every command but `instructions` prints text, outcome first, from renderers in `cli.py`
  (text moved out of `commands.py`; `check` returns `CheckOutcome`, `history` returns
  `History`); `--json` prints one document with `status` (failures, a bad config and a
  refused home included). Colour on the outcome line only on a terminal, off with
  `NO_COLOR`. Progress (`build`, `model`, `parse`, `embed`, `judge`) goes cli → commands →
  pipeline through a `Progress` callable; stages never see it; one stderr line redrawn on
  a terminal without `--json`; one plain "building an index…" line everywhere when a
  build starts (D9). Covers A7 and A8 by tests.
- Manual check for A8 (session agent, under `script` on a throwaway repository of made-up
  TypeScript): progress redrawn in place and cleared, a green outcome line; `--json` on a
  terminal showed only the build line; `NO_COLOR` gave plain text; piped, only the build
  line. No judge call ran there (no pair found).
- The user chose one commit for the whole session (D19).
- Review: `/simplify` skill (three rounds: the commit gate counts a subagent's hand-back
  as a prompt, so code edits after one reopen the review window) and the design read.
  Defects fixed: Hugging Face download bars still showed off a terminal, through an env
  var set in `cli.py`; now the embedder adapter takes `show_bars`, decided once in
  `cli.py`. `sweep --out` that cannot write said `status: "ok"`; now `failed` with the
  error (test added). Also: `status` held on the results and text rendered from typed
  results; one `_CountingJudge` under `_BudgetedJudge`; `CheckOutcome` status derived; a
  typed embedder factory per adapter; one location formatter; the `Terminal` test double
  shared. Left: `waiting` beside `progress`; `_ReportingEmbedder`; two cosmetic nits from
  the last round (the factory's model argument; `_loc` repeating `_lines`).
  `/code-review` low: none.
- Checks: all six PASS.

## 2026-12-06 — S7: messages rewritten (autopilot)

- Every user-visible message rewritten in plain English: what happened, what it means,
  the next step; no ADR or requirement numbers, no stage jargon. `TokiError.reason` (the
  message without class or part name; `str()` kept for `experiments/sweep_judge.py`'s
  prefix match) and `reason_of` (anything else reads as a bug in toki). A failed check
  prints what it was doing (`cli._DOING`), the reason, any rebuild command, and that the
  check only reports. Adapter errors say how to fix them (API key, `claude` CLI, git, lock,
  store, embedders). A machine without git no longer crashes with a traceback. The sweep
  report gains `judge_error`. Covers A9 by `tests/test_messages.py` (now 17 failures);
  the full old/new message list is in `messages.md` for the user's review (A9's manual
  half).
- Review: `/simplify` skill (three rounds) and the design read (no conflicts). Fixes: the
  rebuild advice said once (pipeline's `_REBUILD` dropped); git-missing no longer
  reported as "no commit named …"; `TokiError` stores `reason` once; the test uses
  `reason_of`; `NO_CODE_TO_INDEX` moved next to `NothingToIndexError`;
  `REPOSITORY_CONFIG` used in both judge adapters; the sweep's failure event and
  `judge_error` share one text; a test that every pipeline step has its `_DOING`
  wording; then each git helper takes a `failed=` message, which removed four
  catch-and-reraise blocks and both `GitMissingError` classes. Left: adapter messages
  naming CLI flags (`--wait`, `--home`) also reach experiment callers; `home._git_bytes`
  and `GitRepo._git` remain two runners (different flags and error types); tests pin
  some message text in several files. `/code-review` low (three times): none.
- Checks: all six PASS. Diff about 800 changed lines, past the size line, about 350 of
  them tests; no natural split.

## 2026-12-06 — S8: `toki answer` (autopilot)

- D8 taken as recommended (`assumed`).
- `toki answer <id> right|wrong [--changed|--no-change] [--decision] [--note] [--planted]`
  for the user, `toki answer <id> --agent --decision reuse|extract|keep --evidence TEXT`
  for the coding agent: writes into the `answers.json` of the latest run that showed the
  finding, or `--run`; a unique id start is accepted; fields not given keep what they
  hold. Reads no config. Text or `--json`; exit 2 for a mixed or incomplete command line,
  1 when the run or finding is not found or an id start matches several. `instructions.md`
  rewritten around `toki check` and `toki answer` (no hand-editing `answers.json`).
  `saved_names` lists `snapshot.patch`. Covers A11 (and A7, A9, A10 for `answer`) by tests.
- Review: `/simplify` skill (two rounds) and the design read (no conflicts). Defect fixed:
  `answer` read `answers.json` leniently and `history` strictly, so `answer` could
  promise a count `history` then refused; now one reader, and `answer` refuses a file
  `history` would refuse (test added). Also: the chosen run's document kept from the
  scan; one field map in `_answer_fields`; `ANSWERS`, `USER_FIELDS`, `LLM_FIELDS` defined
  once. `/code-review` low: one claim (malformed JSON escapes `answer()`), dropped as wrong
  (`home.saved` returns `{}` on bad JSON, as `history` reads it). Left: the entry looked up
  again with `next(...)`; `unreadable` kept as a list where only the last is used.
- Checks: all six PASS. Diff about 650 changed lines, a third of it tests.

## 2026-12-06 — S9: `toki status` (autopilot)

- `toki status` reports the repository and HEAD, the main branch and merge base, the config
  and where it came from (and a repository config `--config` overrides), the home, index
  builds (a refused store; whether the base is built under the build key), the judge and
  whether it is ready (and that it sends code to Anthropic), cached embedding weights, and
  `source_roots` against HEAD's files; each problem ends with its fix. No network or
  model call (a test fails if it makes an embedder or judge; the store is opened
  read-only; weights are a cache lookup). Exit 0 when it reported, problems included; 1
  with no repository; 2 for a bad config or refused home, after printing the report.
  Covers A12 (and A7, A9, A10 for `status`) by tests.
- Review: `/simplify` skill (two rounds) and the design read. Boundary break fixed:
  `commands.py` checked the home folder's and the repository config's existence itself;
  now `home.is_made` and `files.repository_config_unused`. Also: `LoadedConfig.kind`;
  one walk for `source_roots`; one plural helper (`commands.count`); `_embedder_adapter`
  also returns the readiness check, and `claude_judge.require_key` beside
  `require_claude`; the work tree's top found once for `status`; `stored_builds` returns
  a sequence; label fallback; a read-only store message that fits; `huggingface_hub`
  added to the forbidden modules for model/ports/stages. Left: the item text is written
  in `commands.py`, so `--json` items are prose; `_config_item` still also compares the
  source string; `_embedder_adapter` returns a 3-tuple unpacked by position.
  `/code-review` low: none.
- Checks: all six PASS.

## 2026-12-06 — S10: `toki setup` (autopilot)

- `toki setup [--yes] [--instructions CLAUDE.md|AGENTS.md]` finds the main branch and the
  top-level source folders (`src`, `lib`, `app`, `apps`, `packages`, `source` holding a
  file at HEAD, after `exclude_globs`), offers `.toki/config.toml` (checked with the same
  rules as any repository config; an existing one is kept) and a toki section in
  `CLAUDE.md` or `AGENTS.md` (an existing section is replaced, never doubled). Each write
  only after a yes or `--yes`; with no terminal and no `--yes` it writes nothing and
  prints what it would write (`status: not_written`). It never commits and writes no
  data. It says `check` and `sweep` send code to Anthropic, then runs the status checks
  and exits as `status` does. Writes go through `files.write_repository_file` (atomic,
  mode kept). `status` now names `toki setup`. Covers A13 (and A7, A9 for `setup`) by
  tests; tried by hand in throwaway repositories (no terminal; `--yes` twice; a
  pseudo-terminal).
- Review: `/simplify` skill (two rounds) and the design read. Defects fixed, each with a
  test: a blank answer or EOF at the "which file" question wrote `CLAUDE.md` without a
  yes and before showing it (ADR-0021 d9); `commands.py` checked file existence itself
  (now `files.repository_file_exists`); a refused `--home` wrote into the repository
  before exiting 2 (the home is now checked first); source folder names matched at any
  depth, so `tests/fixtures/lib` could become a source root (now top level only). Also:
  `with_instructions` returns whether it replaced; one `SETUP_ACTIONS` table; the
  `write_setup_file` pass-through dropped. `/code-review` low: one claim (a git failure
  crashes setup), dropped as wrong (`_setup` runs under `cli._run`). Left: `writes`
  derived from `asks`; `approved` as a set; the chosen instruction file read twice;
  `_source_folders` checks per name.
- Checks: all six PASS.

## 2026-12-06 — S11a: guides (autopilot)

- Rewrote `checking-a-diff.md` (status, check, `--commits`, what a run saves, `answer`,
  `history`, `setup`, troubleshooting with the new messages; anchors kept),
  `installing-toki.md` (first run `toki setup` then `toki check`; the judge sends code to
  Anthropic), `upgrading-toki.md` (an older store is refused and deleted; no migration;
  the commands that went), `running-a-sweep.md`, and `changing-the-configuration.md`;
  `docs/README.md` index rows. Every command and message checked against `--help`, the
  code and `messages.md`; `status`, `setup`, `index` run by hand on a throwaway repository.
- Review (docs-only: fit read, by a fresh agent): guides restated owned detail (exit
  codes, output formats, store and build key, keys allowed without a version) and the
  judge-clearance paragraph four times; moved to links to the reference docs and
  `architecture.md#where-code-can-leave-the-machine`; troubleshooting entries kept in one
  guide each. Every quoted message matched the code.
- Found for S11b (rows in `docs.md`): `sweep --out` help says "(default: stdout)", wrong;
  the `review` stub still points at `toki instructions`; spec A16's grep meets the
  upgrading guide's deliberate list of removed commands.
- Checks: all six PASS.

## 2026-12-06 — S11b: README, CLAUDE.md, close-out (autopilot)

- README Usage names all eight commands; CLAUDE.md overview and Modules; `docs/README.md`
  pipeline row; `configuration.md` and the pipeline reference; `definition-of-done.md`
  (section 3 names `toki answer`/`toki history` and warns the trial repository's pasted
  instructions name a removed command; a new ticked item dated 2026-12-06: adjust at
  merge); `experiments/README.md`; two records' links to moved backlog anchors.
- Ledger: every `open` row resolved (13); FAISS old-layout handling `none` (still
  cleans old `index/` folders). Code: `sweep --out` help and example, the `review` stub
  text and `instructions --help` example now point at `--json` and `toki setup`.
- Record: `docs/records/2026/2026-12-06-cli-redesign.md`; records index regenerated.
  Backlog: three entries closed (review counting stderr; builds not recording the toki; a
  main branch sharing no history), about ten updated to the new commands, three added
  (experiments prune without the lock; `sweep`/reused `index` import torch; small gaps
  left by the redesign). No new ADR (0021 and 0022 already accepted).
  `report-criteria.md` lists how each of A1–A16 was met (A16 met as intended, not
  literally: the upgrading guide maps removed commands to new ones).
- Review: `/simplify` (read of the 15-line code delta: clean) and `/code-review` low:
  none. Surprise noted in the backlog: `experiments/cached_judged_check.py` reads old
  judged stores, which the schema refusal now blocks.
- Checks: all six PASS.

## 2026-12-06 — Close-out

All sessions done; no `open` row in `docs.md`. Left for the user: push the branch and open
a pull request (nothing pushed since S1, D16); D14 (keep the `review` stub); a version tag
(0.2.0 recommended); review `messages.md` (A9's manual half); after merge, run `toki setup`
in the trial repository, whose pasted instructions name `toki review`, and delete its old
store (schema refused). The session folder is deleted in its own commit on the user's yes.
