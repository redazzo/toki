# Commands

Run toki inside a git repository, or name one with `-C PATH`. `toki` on its own prints a
short start guide, and each command's `--help` ends with examples and its exit codes. Every
command prints text, or a single JSON document with `--json`.

| Command | What it does |
|---|---|
| [`toki setup`](#toki-setup) | Writes the repository's configuration and the section that directs its coding sessions to run toki |
| [`toki status`](#toki-status) | Shows what a check or sweep would use here, and what to fix first |
| [`toki check`](#toki-check) | Checks your work for code that copies code already in the repository |
| [`toki answer`](#toki-answer) | Records the agent's decision on a finding, or your answer |
| [`toki history`](#toki-history) | Counts the saved runs and the answers to their findings |
| [`toki sweep`](#toki-sweep) | Lists the copies and near-copies already present in one commit |
| [`toki index`](#low-level-commands) | Builds one commit's index |
| [`toki instructions`](#low-level-commands) | Prints the section that `toki setup` writes |

## toki setup

```bash
toki setup                          # asks before writing each file
toki setup --yes                    # writes both files without asking
toki setup --main develop           # saves the main branch in a new configuration
toki setup --instructions AGENTS.md # puts the section in AGENTS.md
```

Writes `.toki/config.toml` and the toki section of `CLAUDE.md` or `AGENTS.md`. An existing
configuration is kept. An existing toki section is replaced with the current text, so running
`toki setup` again after an upgrade picks up new instructions. Without a terminal and without
`--yes`, it writes nothing and prints what it would write. It never commits, and it ends with
the checks of `toki status`.

## toki status

```bash
toki status
toki status -C ~/code/shop
```

Reports the repository, the main branch, the configuration and where it comes from, the home
directory and its indexes, the embedding model and whether it has been downloaded, and how
many of the repository's files lie under the source folders. Each problem is followed by its
fix. It changes nothing and makes no network or model call, so it is safe to run at any time.

## toki check

```bash
toki check                         # your work against the main branch
toki check --main develop          # your work against develop
toki check --commits main..HEAD    # the commits since main
```

Checks your work as it stands, whether committed, uncommitted or untracked (ignored files
excepted), against the point at which your branch left the main branch. It builds that
commit's index first if none exists, prints the findings, each stated as facts
([Reading findings](findings.md)), and saves the run under toki's home.

It changes no branch, index or file: the snapshot of your work is a commit to which nothing
points, and which git later removes.

A check makes no model call other than the local embedder's. The first check in a repository
builds the index and takes minutes, so a coding session should run it in the background.
While another toki run is building the same index, a check waits up to `--wait` seconds
(2,400 by default).

## toki answer

Each finding receives two answers. The coding agent records its decision, with evidence:

```bash
toki answer f-3c2a --agent --decision keep --evidence 'src/cart.ts:14 rounds half-up; src/order.ts:32 truncates'
```

`--decision` is `reuse` (call the existing code), `extract` (move one implementation to where
both sides can use it) or `keep` (keep both). Your own answer is recorded separately, in your
words:

```bash
toki answer f-3c2a right --changed
toki answer f-3c2a wrong --note 'a guard, not a rule'
```

`right` or `wrong` states whether the finding names a real copy or re-write, whether or not
it is worth changing. `--changed` or `--no-change` states whether it led to a change that you
approved. `--planted` marks a copy that was planted as a test. An id may be shortened to any
prefix that no other finding shares. The answer is written into the latest run that showed
the finding, so it still works after a fix has made the finding disappear; `--run` names
another run.

## toki history

```bash
toki history
toki history --config v1
```

Counts the runs that `toki check` saved for this repository under the configuration: runs,
sessions (one per branch), findings shown, and how many a person read, found right and acted
on. It lists each finding that no person has answered yet, with the run that last showed it.
It checks nothing and prints no code.
Runs saved under other configurations are named but not counted.

## toki sweep

```bash
toki sweep                                     # HEAD; a text summary
toki sweep --rev main --out ~/reports/sweep.json
toki sweep --json > ~/reports/sweep.json
```

Lists the copies and near-copies already present in one commit, in groups: copy groups first,
the largest first, then near-copy groups by their best cosine. It builds the commit's index
first if none exists; an index that a check built for the same commit serves the sweep too. It
is report-only, and nothing judges the groups. Unlike a check, a sweep has no time budget and
does not fail open: a setup error stops it with a message that names the fix.

Code that is copied on purpose can be declared in `.toki/sweep.toml` at the swept commit, so
that the sweep leaves it out. [Sweeping a repository](sweep.md) covers the file, the report
and how to read it.

## Low-level commands

- **`toki index`** builds one commit's index, or reuses it if it exists (`--rev`, default
  `HEAD`). `check` and `sweep` build the index they need by themselves. Use `--rebuild` to
  replace a damaged index, or `toki index --rev main` to build the main branch's index ahead
  of a first check.
- **`toki instructions`** prints the section that `toki setup` writes into `CLAUDE.md` or
  `AGENTS.md`.

## Common options

These go before or after the command. Not every command takes every option; each command's
`--help` lists the options it takes.

| Option | Meaning |
|---|---|
| `-C PATH` | Run in the repository at `PATH`. |
| `--home DIR` | Where indexes and saved runs are kept. Default: `$TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`. |
| `--config CONFIG` | A shipped configuration's name (`v6`) or a TOML file's path. Default: the repository's `.toki/config.toml`, else `v6`. |
| `--main BRANCH` | The main branch. Default: `main` under `[repository]` in `.toki/config.toml`, else the branch `origin/HEAD` points at, else `main`, else `master`. |
| `--wait SECONDS` | How long to wait for another run's lock. |
| `--json` | Print one JSON document instead of text. |

Saved runs quote the code they checked, so toki refuses a home directory inside the
repository it checks.

Every option, output line and exit code is in the guides
[Check a diff](https://github.com/redazzo/toki/blob/main/docs/guides/checking-a-diff.md) and
[Run a sweep](https://github.com/redazzo/toki/blob/main/docs/guides/running-a-sweep.md).
