---
kind: decision
date: 2026-12-06
status: superseded
---

# ADR-0021: toki's command line has everyday and low-level commands, one home per repository, and readable output

- **Status:** Superseded by [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) (decisions 3 and 6),
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decision 10) and
  [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) (decisions 1, 2, 4, 5 and 7 to 9, and the amendments; 2026-12-20). Accepted (2026-12-06), on the user's approval of the CLI redesign's spec and
  plan; amended 2026-12-06 by [ADR-0023](./0023-setup-saves-the-main-branch.md) and 2026-12-14 by [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md). Written under autopilot before any code moved, with the open choices taken as
  recommended; the user sees the text in the effort's report.
- **Date:** 2026-12-06
- **Supersedes:** [ADR-0019](./0019-toki-review-is-a-command-in-the-package.md): its
  decisions 1 to 3 (`toki review` with `--tally`; `review.py` and `adapters/review_home.py`;
  `review.py` runs `index` and `check` through a callable) and its amendment (`review.py`
  reads the config itself) are replaced by decisions 1, 2, 3 and 8 here. Its decision 4 (N5)
  is restated as decision 10. Its decision 5 (`scripts/review.py` goes) is done and not
  restated.
- **Amends:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the invariant
  "only `pipeline.py` and `cli.py` import adapters" gains `commands.py` (decision 3). This
  carries forward ADR-0019's amendment of it, with the module renamed, so it is still
  ADR-0001's second amendment, not a third.
- **Builds on:** [ADR-0010](./0010-judge-filters-invoking-llm-decides.md): the findings the
  invoking LLM reads are unchanged.
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), decision 4: the
  default home is the path it names, and decision 2 below keeps every home out of toki's
  working tree. [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md): the
  sweep stays report-only, with its own judge-call budget and its own setup errors.
  [ADR-0020](./0020-judge-clearance-names-no-harness.md), decision 3: where it names `toki
  review`, the run it means is now `toki check`; the clearance is unchanged.
  [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md): how a command finds or builds
  the index it needs.

## Context

toki is now a tool of its own, installed from its git repository and run in any repository
(ADR-0019, ADR-0020). Its commands grew one at a time and show it:

- `index`, `check` and `sweep` need a data directory (`--data`) and the repository as an
  argument; only `review` works out a home, a per-repository directory and a lock. A sweep
  cannot find the index a review built unless the user knows the layout.
- A check needs a base index that someone built first, by hand, with `toki index`.
- `review` defaults the repository, base, config and home; the others default nothing.
  `--tally` turns `review` into another command. `--config` is defined twice.
- `review.py` runs the CLI inside its own process: it calls `cli.main`, discards stdout,
  counts any stderr as a warning and reads the findings back from a temporary file. That
  rules out structured results and progress.
- `index`, `check` and `sweep` print JSON; `review` prints text with no `--json`. Messages
  name stages, requirement numbers and config keys, and give no next step.
- The main branch is assumed to be `main`. Exit codes differ from command to command.
- A repository cannot keep a config of its own: `--config` takes a shipped name or a path.

The user asked for a command line that someone new to toki can use from inside a repository
with no options, with messages that say what happened and what to run next. toki is new, so
no backward compatibility is needed (user, 2026-12-06).

## Decision

In the context of toki's command line, facing two styles of command, two storage models and
output written for machines, we decided for **a git-style split into everyday and low-level
commands that share one home per repository, a commands module that calls the pipeline
for results, and text output by default** (and against keeping `review` as the one friendly
command over the others, or wrapping the old commands in a new front end) to make toki
usable with no options from inside a repository, accepting that every caller of the old
commands has to change.

1. **Everyday and low-level commands.** The everyday commands are `toki check` (uncommitted
   work against the main branch; `--commits A..B` for two commits), `toki sweep` (HEAD by
   default), `toki status`, `toki setup`, `toki history` and `toki answer`. The low-level
   ones are `toki index` and `toki instructions`. `toki review` and `--tally` go: `check`
   does what `review` did, and `history` what `--tally` did. A hidden `review` stays for a
   time that prints what to run instead and exits 2, so a session whose pasted instructions
   still name `toki review` is told what to change; whether it stays is decided when the
   effort closes. `toki` with no command prints a short start guide and exits 0. Each
   command's `--help` ends with examples and cites no ADR or requirement number.
2. **One home, outside the repository checked.** Every command that reads or writes a
   repository's data uses the same directory, `<home>/<repo-key>/`, which holds the store
   and index builds, the saved runs and the lock. The home is `--home`, else `TOKI_HOME`,
   else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`. The repo key is today's: the
   repository's name and a hash of its common git directory, the same from every worktree.
   A home inside the repository being checked, or inside toki's own checkout, is refused
   (bad command line, exit 2); a home inside some other git working tree is not, since some
   people keep their home directory as one. No command takes `--data` or the repository as
   an argument; a harness that wants its own location passes `--home`. Old data and run
   folders are not migrated.
3. **`cli.py` parses and prints; `commands.py` holds the order of steps; `pipeline.py` does
   the work.** `review.py` becomes `commands.py`, the order of steps of the everyday
   commands. `adapters/review_home.py` becomes `adapters/home.py`: the home, the repo key,
   the lock, the run folders, the snapshot commit and every git call. `commands.py` calls
   `pipeline` functions and gets their result objects; it never calls `cli.main`, reads
   output back or writes a temporary findings file. It may import adapters (`home.py`,
   `files.py`) and builds no implementation of a port: `pipeline.py`, with `cli.py`, and
   `experiments/` stay the composition roots. The import layers become
   `cli > commands > pipeline > adapters | stages > ports > model`. Only `pipeline.py`,
   `cli.py` and `commands.py` import adapters.
4. **Run from inside the repository.** A command works on the repository the current
   directory is in; `-C PATH` names another. The main branch is the one `origin/HEAD` points
   at, else a local `main` or `master`; `--main` overrides it. When none is found the
   message names `--main`. `-C`, `--home`, `--config`, `--main`, `--wait` and `--json` are
   global options, defined once.
5. **Text by default, one JSON document with `--json`.** Each everyday command, and
   `index`, prints readable text on stdout, outcome first; with `--json` it prints one JSON
   document instead, with the outcome in a `status` field. Text is the default even when
   stdout is not a terminal, since a coding session reads the text it captures. Colour and
   progress appear only on a terminal, never with `--json`, and `NO_COLOR` turns colour
   off. Diagnostics go to stderr. One plain line on stderr says when a first index build
   starts, even off a terminal: a first build takes minutes, and a session's command may
   time out.
6. **Progress is a callback.** Long steps (model load, parsing, embedding, judging) report
   progress through a plain callable that `cli.py` passes through `commands.py` into the
   `pipeline` functions. Stages never see it. `cli.py` decides whether and how to print it.
7. **Exit codes.** For every command: 0 when it did its job, 1 when it failed, 2 for a bad
   command line or config. One exception, stated in `--help`: `toki check` exits 0 for
   anything after a valid command line, a failed-open check and a bad config included. The
   check is report-only and its caller goes on (N6); a script, hook or CI step cannot read
   the instruction text, and exit 1 would stop it. The text and the `status` field say what
   happened. The sweep keeps ADR-0015's rule: when it made judge calls and every one
   failed, it writes its report and exits 1.
8. **Config: a shipped one, or the repository's own on top of one.** `--config` names a
   shipped config or a file. Without it, `.toki/config.toml` at the repository root is
   used when present, else the shipped default. The repository's file names a shipped
   config with `extends`. With no `version` of its own it may set only keys that cannot make
   a stored index, transform or cached verdict wrong (`source_roots`, `judge_backend` and
   the time and judge-call budgets, say; the configuration reference holds the list); any
   other key needs a `version` of its own, not a shipped config's, and the error says so.
   Those keys still change what a check or sweep reports (`source_roots` sets the sweep's
   scope and the module map), so the overrides, or a hash of them, are recorded in each
   run's `run.json` and in the findings and sweep documents, and `history` groups runs by
   version and that hash. `cli.py` builds the one `Config` (N4); when it cannot, `check`
   reports that it failed open and exits 0, so the exception in ADR-0019's amendment, where
   `review.py` read the config itself, ends. Errors name the file, the key and what is
   accepted.
9. **What `toki setup` writes.** `setup` detects the main branch and the source folders,
   then writes `.toki/config.toml` and offers a toki section for `CLAUDE.md` or `AGENTS.md`
   (whichever exists; it asks when both or neither do). It writes each file only after a
   yes, or with `--yes`; with no terminal and no `--yes` it writes nothing and prints what it
   would write. A second run replaces a toki section already there, never adds a second.
   It never commits. It is the first command that writes inside the repository it works on,
   and it writes config and instructions only, never data.
10. **N5 still holds, and the judge says where code goes.** Neither `commands.py` nor
    `adapters/home.py` opens a network connection or calls a model; code leaves the machine
    only through the adapters the pipeline uses, under their clearances. A run by hand is now
    the main path, and ADR-0020 does not clear one on a repository no Claude coding agent
    works on, so the start guide, `setup` and `status` say that the judge sends code to
    Anthropic.

### Alternatives considered

- **Keep `review` as the friendly command, and the others as they are.** Leaves two storage
  models and two styles, and a sweep still cannot find the review's index.
- **A new front end that calls the old commands.** Keeps the screen-scraping that rules out
  structured results and progress.
- **JSON by default, or text only on a terminal.** A coding session captures stdout and reads
  it; JSON or a mode switch on `isatty` makes it read a different output from a person's.
- **Exit 1 when a check fails open.** Stops scripts and hooks that cannot read the
  instruction text, on a check that is report-only.
- **Derive a repository config's version from a hash of its overrides.** Every override
  would make a new version, so every edit to `source_roots` would rebuild the index.
- **Refuse a home inside any git working tree.** People who keep their home directory as a
  dotfiles working tree could not run toki at all.
- **Keep `--data` on `index` for harnesses.** Two ways to name a location; `--home` covers
  it.

## Consequences

- **Positive:** `toki check` works from inside a repository with no options and no prior
  `toki index`; every command finds the data the others wrote; `commands.py` gets results as
  objects, so it can show progress and needs no temporary files; one exit code rule and one
  output rule for every command.
- **Negative / accepted trade-offs:** every caller of `review`, `--tally`, `--data` and the
  positional repository has to change, and the instruction text already pasted into
  repositories names `toki review`; old data directories and run folders are left behind;
  `commands.py` sits between `cli.py` and `pipeline.py`, one more layer; a repository's
  config file is read from its working tree, so an uncommitted edit to it applies; exit 0
  from `check` says nothing about the result, which only the text or the `status` field
  gives.
- **Invariants this protects:** no I/O outside `adapters/`; only `pipeline.py`, `cli.py` and
  `commands.py` import `adapters/`; only `pipeline.py`, `cli.py` and `experiments/` build
  implementations of ports; `commands.py` never calls `cli.main` or reads printed output;
  stages never see the progress callback; no home inside the repository checked or inside
  toki's working tree; one `Config` per run, built by `cli.py`, with a repository's
  overrides recorded in the run; `toki check` exits 0 after a valid command line; no command
  writes in the repository it works on except `setup`, after a yes.

## References

- [ADR-0019](./0019-toki-review-is-a-command-in-the-package.md): the decision this
  supersedes.
- [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md): index builds, the build key and
  the lock.
- `src/toki/cli.py`, `src/toki/review.py`, `src/toki/adapters/review_home.py`: the code that
  changes. `pyproject.toml`: the import-linter contracts.
- [Pipeline reference](../reference/diff-check-pipeline.md): the command line as built.

## Amendment, 2026-12-06

[ADR-0023](./0023-setup-saves-the-main-branch.md): `toki setup --main BRANCH` saves the
branch under `[repository]` in the `.toki/config.toml` it creates, outside `Config`, and
every command uses the saved branch when `--main` is not given, ahead of detection
(decisions 4 and 9).

## Amendment, 2026-12-14

[ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) removes the judge from `toki check` and `toki sweep`. Each decision stands, less what
named the judge:

- **Decision 7.** A sweep makes no judge call, so its rule for a sweep whose calls all
  failed lapses. The other exit codes stand.
- **Decision 8.** `judge_backend` and the judge-call budget, named as keys a repository's
  config may set, are now ignored with a warning, like every judge key.
- **Decision 10.** Its rule stands: neither `commands.py` nor `adapters/home.py` opens a
  network connection or calls a model. Its second half lapses: no command sends code to
  Anthropic, so the start guide, `setup` and `status` no longer say that one does.
