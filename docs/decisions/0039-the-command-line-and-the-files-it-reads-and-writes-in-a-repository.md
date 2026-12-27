---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0039: toki's command line has everyday and low-level commands and one home outside the repository, and reads and writes only the repository files it lists

- **Status:** Superseded in part by [ADR-0042](./0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md) (decisions 8 and 9, and the
  invariant on the files toki writes in a repository; 2026-12-20) and by
  [ADR-0043](./0043-a-home-may-be-inside-the-repository-checked-and-git-ignores-it.md)
  (decision 2, and the invariant on where the home may be; 2026-12-22); decisions 1, 3 to
  7, 10 and 11 in force. Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day and of its decisions D3 (the hidden `review` command is removed) and D4 (no
  compatibility before 1.0). Written under autopilot; the user reads the text in the
  effort's report, and the merge answer is the acceptance. Amended 2026-12-20 (decision 5:
  no repository, Ctrl-C, and `check`'s `--json` failure) and 2026-12-27 (decision 10: the
  distribution is named `toki-check`).
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0021](./0021-command-line-for-everyday-use.md), decisions 1, 2, 4, 5 and 7 to 9, with
  its two amendments: decision 1's hidden `review` is removed (decision 1 here), and the
  judge keys named in decision 8's examples lapse. Its decisions 3 and 6 went to ADR-0033 and
  its decision 10 to ADR-0034, so ADR-0021 is now wholly superseded.
  [ADR-0023](./0023-setup-saves-the-main-branch.md), whole.
  [ADR-0018](./0018-rename-yotadiff-to-toki.md), whole, with its amendment: its invariant's
  list of the target-repository files toki reads, which was short of the truth, is replaced
  by decision 9 here, and its decision 6 (the earlier ADRs renamed once) is history.
  The decision map below says where each went.
- **Builds on:** [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md)
  (`cli.py` parses and prints, `commands.py` holds the order of steps, `pipeline.py` does
  the work; progress is a callback) and
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), decision 8 (no data
  from a non-public repository inside toki's working tree). How index builds are found,
  made, locked and pruned is the subject of
  [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md).

## Context

The command line was decided by ADR-0021 (2026-12-06), when toki became a tool run from
inside any repository. Two later ADRs changed it without restating it: ADR-0023 saved the
main branch in the repository's config, and ADR-0027 removed the judge, whose keys and call
budget ADR-0021's decisions 7, 8 and 10 still named. The name and the files toki reads in a
target repository were decided by ADR-0018 (2026-12-05), before the command line had a
config file of its own. Read together today, they disagree with the code in three places:

- **The files toki touches in a repository.** ADR-0018's invariant says
  "`.toki/modules.toml` and `.toki/sweep.toml` are the only target-repository files it
  reads". Since then toki reads the repository's `.toki/config.toml` (ADR-0021, decision 8),
  the workspace manifests the module map is derived from (ADR-0027, decision 15), and
  `CLAUDE.md` or `AGENTS.md`, which `toki setup` writes (ADR-0021, decision 9). A reader
  asking what toki may touch in their repository gets a wrong answer.
- **The hidden `review`.** ADR-0021, decision 1, kept a hidden `review` that says what
  replaced it, "for a time", and left whether it stays to the close of the CLI redesign. That
  effort closed and the command is still there.
- **Backward compatibility with no end.** ADR-0021 rests "no backward compatibility" on
  "toki is new" (user, 2026-12-06). toki is now public, released as tagged versions (v0.7.1),
  and installed from those tags; nothing said when that changes.

On 2026-12-20 the user approved restating the ADRs in force one per subject (the
rationalisation), with the hidden `review` removed (D3) and the compatibility rule "none
before 1.0; from 1.0, the release notes say what breaks" (D4). This ADR restates the command
line, the repository's own files and toki's name.

## Decision

In the context of toki's command line and what it reads and writes in the repository it runs
on, facing a command line decided once and changed twice, a list of repository files that was
no longer true, and a compatibility rule with no end, we decided for **one statement of the
command line as it is, with the hidden `review` gone, one list of every file toki reads or
writes in a target repository, and a compatibility rule that names when it changes** (and
against amending ADR-0021 a third time, or keeping the hidden `review` until a later release)
to achieve one file that says what a person or a coding session meets when they run toki,
accepting that an old command line naming `toki review` now gets a plain argument error.

1. **Everyday and low-level commands.** The everyday commands are `toki check` (uncommitted
   work against the main branch; `--commits A..B` for commit B against commit A), `toki
   sweep` (HEAD by default), `toki status`, `toki setup`, `toki history` and `toki answer`.
   The low-level ones are `toki index` and `toki instructions`. There is no `review`
   command: the hidden one that said what replaced it is removed, so `toki review` is an
   unknown command, a bad command line. `toki` with no command prints a short start guide and
   exits 0. Each command's `--help` ends with examples and its exit codes and cites no ADR or
   requirement number. Every message a person can see says what happened and the next step,
   with no stage name, requirement or decision number, or Python error class.
2. **One home, outside the repository checked.** Every command that reads or writes a
   repository's data uses one directory, `<home>/<repo-key>/`, which holds the store and the
   index builds (`data/`), the saved runs (`runs/`) and the locks. The home is `--home`, else
   `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`. The repo key is the
   repository's name and a hash of its common git directory, the same from every worktree.
   Runs and builds quote the code checked, so a home inside the repository checked, or inside
   toki's own checkout, is refused as a bad command line (exit 2, `check` included); a home
   inside some other git working tree is not, since some people keep their home directory as
   one. No command takes a data directory or the repository as an argument; a harness that
   wants its own location passes `--home`.
3. **Run from inside the repository.** A command works on the repository the current
   directory is in; `-C PATH` names another. The main branch is `--main`'s, else the one the
   repository's own config saves (decision 7), else the one `origin/HEAD` points at, else a
   local `main` or `master`; when none is found, the message names `--main`. The global
   options, `-C`, `--home`, `--config`, `--main`, `--wait` and `--json`, are defined once and
   go before the command or after it.
4. **Text by default, one JSON document with `--json`.** Each everyday command, and `index`,
   prints readable text on stdout, its outcome first; with `--json` it prints one JSON
   document instead, with the outcome in a `status` field, failures included. Text is the
   default even when stdout is not a terminal, since a coding session reads the text it
   captures. Colour and the progress line appear only on a terminal, never with `--json`, and
   `NO_COLOR` turns colour off. Diagnostics go to stderr. One plain line on stderr says when a
   new index build starts, even off a terminal: a first build takes minutes, and a session's
   command may time out.
5. **Exit codes.** For every command: 0 when it did its job, 1 when it failed, 2 for a bad
   command line, config or home. One exception, stated in `--help`: `toki check` exits 0
   after any valid command line, a check that failed open and a bad config included. The
   check is report-only and its caller goes on (N6); a script, hook or CI step cannot read the
   instruction text, and exit 1 would stop it. Its text and its `status` field say what
   happened. `toki status` reports a bad config or a refused home beside everything else it
   finds, then exits 2; any other problem it finds is its job done.
6. **Config: a shipped one, or the repository's own on top of one.** `--config` names a
   shipped config or a file. Without it, the repository's `.toki/config.toml`, read from its
   working tree, is used when present, else the shipped default, which the
   [configuration reference](../reference/configuration.md) names. The repository's file
   names a shipped config with `extends`. With no `version` of its own it may set only the
   keys that cannot make a stored index or a fitted transform wrong (the configuration
   reference lists them); any other key needs a `version` of its own, not a shipped config's,
   and the error says so. Those keys still change what a run reports, so they are recorded
   as the run's overrides, in each run's `run.json`, the findings document and the sweep
   report, and `toki history` counts the runs of one version and one set of overrides
   together. `cli.py` builds the one `Config` (N4); when it cannot, `check` fails open and
   exits 0, and any other command exits 2. Errors name the file, the key and what is
   accepted. A judge key is ignored with a warning
   ([ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 11).
7. **The `[repository]` table: what toki knows of the repository, outside `Config`.** A
   `[repository]` table in `.toki/config.toml` says what toki needs to know of the
   repository rather than of the check. Its one key, `main`, names the main branch. It is no
   part of `Config`: it sets no override, changes no version, and nothing stored depends on
   it. It is read from the repository's own file whatever config `--config` names, since it
   belongs to the repository, not to a config; `cli.py` reads it and passes it in with the
   request, so `commands.py` reads no config. A table with another key, or a value that is
   not a non-empty string, is a config error naming it.
8. **What `toki setup` writes.** `setup` finds the main branch and the source folders, then
   offers two files: `.toki/config.toml`, extending the shipped config `--config` names,
   with the source folders it found and, when `--main` named the branch, that branch under
   `[repository]` (a branch found without `--main` is found again each time, so it is not
   saved); and a toki section for `CLAUDE.md` or `AGENTS.md`, whichever the repository has
   (it asks when both or neither do), holding the text `toki instructions` prints. It writes
   each file only after a yes, or with `--yes`; with no terminal and no `--yes` it writes
   nothing and prints what it would write. A `.toki/config.toml` already there is kept as it
   is. A second run replaces a toki section already there, never adds a second. It never
   commits. It ends with `toki status`'s checks, made without `--main`, so they show what
   later commands meet.
9. **Every file toki reads or writes in a target repository.** These, and no others:
   - **Read from the working tree:** `.toki/config.toml` (decisions 6 and 7), by every
     command but `answer` and `instructions`; `CLAUDE.md` and `AGENTS.md`, by `setup` only,
     to find a toki section.
   - **Read at a commit, through git:** the repository's source files, which toki parses;
     `.toki/modules.toml` and the workspace manifests the module map is derived from, by
     `check` when its config's `module_map` setting asks for the repository's map
     ([ADR-0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md);
     the [pipeline reference](../reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests)
     lists the manifests); `.toki/sweep.toml`, by `sweep` only
     ([ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
     decision 5). toki never runs a file it reads.
   - **Written:** `.toki/config.toml` and the toki section of `CLAUDE.md` or `AGENTS.md`, by
     `setup` only, after a yes (decision 8): config and instructions, never data.
   - **Git:** toki reads the repository's refs and history. To check uncommitted work,
     `check` commits a snapshot of the working tree, built in a copy of the git index with
     no ref pointing at it, so only unreferenced objects are added to the object store; the
     repository's own index, working tree, refs and config are left as they are, and none of
     its hooks runs.

   Everything else toki writes goes under the home (decision 2). A new file toki reads or
   writes in a target repository changes this list, and so needs an ADR.
10. **The name is toki, with no fallback for yotadiff.** The distribution, the package
    (`src/toki/`), the command, the error base class (`TokiError`), the target-repository
    files (`.toki/`), the environment variables (`TOKI_HOME`; `TOKI_LIVE=1` for tests that
    call a paid API) and the default home carry the name toki only. The old names are not
    read: no `.yotadiff/` lookup, no `YOTADIFF_` variable, no `~/.local/share/yotadiff`, no
    `yotadiff` command or import alias. `toki` is taken on PyPI by an unrelated project;
    toki is installed from its git repository, so that blocks nothing, and if it is ever
    published the distribution needs another name while the import name and command stay
    `toki`. Records and experiment logs written before the rename say yotadiff and mean toki.
11. **Compatibility: none before 1.0; from 1.0, the release notes say what breaks.** What a
    caller relies on is the commands, their options and exit codes, the `--json` documents,
    the files of decision 9 and their formats, and the data under the home. Before version
    1.0 a release may change any of them with no fallback, alias or migration: a changed
    command is not kept beside the new one, and data under the home is not migrated (a store
    or build in another format is refused with the command that fixes it, ADR-0040, decision
    12). From 1.0, a release that breaks any of them says in its release notes what breaks
    and what to do.

### Alternatives considered

- **Amend ADR-0021 a third time.** Its decisions 1, 7 and 8 would each need a correction,
  the third amendment the decisions README rules out, and the reader would still read three
  files.
- **Keep the hidden `review` until a later release.** It costs a parser, a message and
  their tests, for a command line the shipped instruction text stopped naming at the CLI
  redesign;
  before 1.0 nothing promises it (decision 11).
- **Keep ADR-0018's list of repository files and correct it by amendment.** The list is the
  part a reader relies on, and it is about the command line's files more than the rename;
  stated beside the commands that read and write them, it is checked against the same code.
- **Promise compatibility now.** toki is at 0.x, its command line and data formats still
  change with each effort, and a promise would need fallbacks and migrations that ADR-0021
  and ADR-0022 chose to drop.
- **JSON by default, or text only on a terminal; exit 1 when a check fails open; a
  repository config's version from a hash of its overrides; refusing a home inside any git
  working tree; a `--data` option beside `--home`; a `Config` field, or a flag in the
  instruction text, for the main branch.** Rejected in ADR-0021 and ADR-0023 for reasons
  that still hold: a coding session reads the text a person reads; a report-only check must
  not stop a script; every override would rebuild the index; people who keep their home
  directory as a working tree could not run toki; two ways to name a location; and the main
  branch changes nothing stored, while a flag in the instructions leaves `toki status` and a
  person's `toki check` without it.

## Consequences

- **Positive:** one file says what a person or a coding session meets when they run toki,
  and what toki may touch in their repository; a reader of `.toki/` or of a run's effect on
  `.git` can check it against decision 9. The compatibility rule says when it changes.
- **Negative / accepted trade-offs:** an instruction text or script that still runs `toki
  review` gets an argument error, not a pointer to `toki check`. Before 1.0 any release may
  break a caller, and old data under the home is left behind or refused. A repository's
  config file is read from its working tree, so an uncommitted edit to it applies, while the
  module map's and the sweep's files are read at the commit checked. `check` adds
  unreferenced objects to the repository's object store, which git's own garbage collection
  removes. `toki check`'s exit 0 says nothing about the result, which only the text or the
  `status` field gives.
- **Invariants this protects:** every command keeps its data under one home, never inside
  the repository checked or inside toki's working tree; one `Config` per run, built by
  `cli.py`, with a repository's overrides recorded in the run; `toki check` exits 0 after a
  valid command line; toki reads in a target repository only the files decision 9 lists and
  writes only `.toki/config.toml` and the toki section of `CLAUDE.md` or `AGENTS.md`, by
  `setup` after a yes, never committing; no command, path or variable carries the old name.

## Decision map

Every decision of the ADRs this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0021 d1 (everyday and low-level commands; `review` and `--tally` go; the start guide; `--help` with examples and no ADR number) | d1 |
| ADR-0021 d1 (a hidden `review` stays for a time and exits 2; whether it stays is decided when the effort closes) | d1: removed (D3) |
| ADR-0021 d2 (one home outside the repository checked; the repo key; refused homes; no `--data` or positional repository) | d2 |
| ADR-0021 d2 (old data and run folders are not migrated) | d11 |
| ADR-0021 d3 (`cli`, `commands`, `pipeline`; the layers; `home.py`'s contents) | ADR-0033 d3 to d5 (mapped there) |
| ADR-0021 d4 (run from inside the repository; how the main branch is found; global options) | d3 |
| ADR-0021 d5 (text by default, one JSON document with `--json`; colour, progress and the build line) | d4 |
| ADR-0021 d6 (progress is a callback) | ADR-0033 d6 (mapped there) |
| ADR-0021 d7 (exit codes; `check`'s exception) | d5 |
| ADR-0021 d7 (a sweep whose judge calls all failed exits 1) | lapsed: no sweep makes a judge call (ADR-0021's amendment of 2026-12-14) |
| ADR-0021 d8 (a shipped config or the repository's on top; overridable keys; overrides recorded; one `Config`; `check` fails open on a bad one) | d6 |
| ADR-0021 d8 (`judge_backend` and the judge-call budget among the keys a repository's config may set) | lapsed: judge keys are ignored with a warning (ADR-0035 d11); the keys allowed are the configuration reference's list |
| ADR-0021 d8 (the exception in ADR-0019's amendment, where `review.py` read the config, ends) | done, not restated |
| ADR-0021 d9 (what `setup` writes; after a yes; one section; never commits; config and instructions only) | d8 and d9 |
| ADR-0021 d10 (N5; no network or model call in `commands.py` or `home.py`) | ADR-0034 d2 (mapped there) |
| ADR-0021 Supersedes line (ADR-0019 d1 to d5 and its amendment) | done, not restated: ADR-0019's decisions are in d1, d6 here and in ADR-0033 and ADR-0034 |
| ADR-0021 Amends line on ADR-0001's invariant (`commands.py` imports adapters) | ADR-0033 d4 (mapped there) |
| ADR-0021 context ("toki is new, so no backward compatibility is needed") | d11, with an end: version 1.0 |
| ADR-0021 invariants | d2, d5, d6, d9 and this ADR's invariants; the import and I/O rules are ADR-0033's |
| ADR-0021 amendment 2026-12-06 (ADR-0023: the saved main branch) | d3, d7 and d8 |
| ADR-0021 amendment 2026-12-14, decision 7 (the sweep's failed-calls rule lapses) | lapsed, as above |
| ADR-0021 amendment 2026-12-14, decision 8 (judge keys ignored with a warning) | ADR-0035 d11 |
| ADR-0021 amendment 2026-12-14, decision 10 (no command sends code to Anthropic) | ADR-0034 d2 (mapped there) |
| ADR-0023 d1 (a `[repository]` table with one key, `main`, outside `Config`) | d7 |
| ADR-0023 d2 (the order: `--main`, the saved branch, `origin/HEAD`, `main` or `master`; read whatever `--config` names; `cli.py` passes it in) | d3 and d7 |
| ADR-0023 d3 (`setup --main` saves the branch; a found branch is not saved; a file already there is kept; the closing checks run without `--main`) | d8 |
| ADR-0023 Amends and Builds on lines (ADR-0021 d4, d8, d9) | d3, d6, d7 and d8 |
| ADR-0018 d1 (the name and its spellings) | d10 |
| ADR-0018 d2 (`.toki/modules.toml` and `.toki/sweep.toml`) | d9; their contents are ADR-0038 d3 and ADR-0037 d5 |
| ADR-0018 d3 (`TOKI_LIVE`; the data directory under `~/.local/share/toki`; the existing one moved) | d10 and d2; the move is done, not restated |
| ADR-0018 d4 (no fallback for the old names) | d10 |
| ADR-0018 d5 (the PyPI clash is accepted) | d10 |
| ADR-0018 d6 (the earlier ADRs get the new name once; records and logs keep yotadiff; text a hash pins keeps the old name) | done, not restated; that records and logs mean toki by yotadiff is d10 |
| ADR-0018 Amends lines (ADR-0012 d3, ADR-0015 d5, ADR-0014 d4: the renamed paths) | ADR-0038 d3, ADR-0037 d5 and ADR-0034 d8, which name the paths |
| ADR-0018 invariant (the package, command, paths and variables carry the name toki only) | d10 |
| ADR-0018 invariant (`.toki/modules.toml` and `.toki/sweep.toml` are the only target-repository files read) | d9, which lists every file read or written |
| ADR-0018 invariant (the import-linter contracts name the `toki` package) | ADR-0033 d7 |
| ADR-0018 amendment 2026-12-05 (a link to a renamed file is pointed at the new name, in any ADR, text unchanged) | moved to the [decisions README](./README.md#supersede-or-amend), which holds it |

## References

- [Pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy):
  the commands, their output, exit codes, the home, `setup` and the saved runs as built.
- [Configuration reference](../reference/configuration.md#the-repositorys-own-config): the
  repository's own config, the keys it may set without a version, and the `[repository]`
  table.
- [README](../../README.md#usage) and the [guides](../README.md#guides): how to run the
  commands.
- `src/toki/cli.py` (the commands, global options, start guide, exit codes,
  `DEFAULT_CONFIG`), `src/toki/commands.py` (`setup_plan`, `status`, `check`),
  `src/toki/adapters/home.py` (the home, the repo key, `snapshot`),
  `src/toki/adapters/files.py` (`REPOSITORY_CONFIG`, `INSTRUCTION_FILES`,
  `repository_main`), `src/toki/model/config.py` (`OVERRIDABLE_KEYS`),
  `src/toki/adapters/module_map.py` (`OVERRIDE_PATH`), `src/toki/adapters/sweep_file.py`
  (`SWEEP_FILE_PATH`).

## Amendment, 2026-12-20

From the least-surprise effort, on the user's approval of its plan and of its decisions D1
and D2, before any code moved. Decision 5's rule stands; this adds two cases it did not
state and says where one field goes.

- **No repository is a bad command line.** A `-C` that names no directory, and a place in
  no git working tree, exit 2 in every command that works on a repository, as a refused
  home does; they exited 1, a failure, though nothing had started. `toki check` still exits
  0 after them, its text and `status` saying what happened, for the reason decision 5
  gives. `toki instructions` reads no repository, so neither case reaches it.
- **Ctrl-C stops any command with exit 130.** A command stopped by Ctrl-C prints one line
  on stderr saying that it was stopped, with `--json` one document saying so too, and exits
  130, the code a shell gives a program stopped that way. It printed a Python traceback.
  `toki check` is no exception: a check the person running it stopped did not fail open,
  and whoever stopped it is not waiting on its report.
- **`check`'s `--json` failure names its error.** The document of a check that failed open
  gains an `error` field, the text of its `failure`'s message, so every command's failure
  document has `status` and `error`; `failure` stays, so nothing a caller reads goes away.
  Decision 4 already allowed the field.

The codes, as they now stand: 0 when the command did its job; 1 when it started and could
not finish; 2 for a bad command line, config or home, or no repository; 130 when Ctrl-C
stopped it. `toki check` exits 0 after any valid command line, and 130 when stopped.

## Amendment, 2026-12-27

Decision 10: the distribution is named `toki-check`, on the user's choice of that name
(2026-12-27), so that toki can be published to PyPI, where `toki` is another project's.
Nothing else changes: the package (`src/toki/`), the command, `TokiError`, `.toki/`,
`TOKI_HOME`, `TOKI_LIVE` and the default home stay `toki`. Only the installer sees the new
name (`uv tool uninstall toki-check`), and an install made under the old name is removed
by that name before the new one goes in
([Upgrading toki](../guides/upgrading-toki.md#1-upgrade-toki)). This amendment publishes
nothing: publishing is its own decision.
