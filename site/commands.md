# Commands

Run toki inside a git repository, or point it at one with `-C PATH`. `toki` on its own
prints a short start guide, and every command's `--help` ends with examples and its exit
codes. Every command prints text, or one JSON document with `--json`.

| Command | What it does |
|---|---|
| [`toki setup`](#toki-setup) | Write the repository's config and coding-session instructions |
| [`toki status`](#toki-status) | Show what toki would use here, and what to fix first |
| [`toki check`](#toki-check) | Check your work for duplicated code |
| [`toki answer`](#toki-answer) | Record an answer to a finding |
| [`toki history`](#toki-history) | Count the answers over the saved runs |
| [`toki sweep`](#toki-sweep) | Report copies and near-copies across a whole commit |
| [`toki index`](#low-level-commands) | Build one commit's index |
| [`toki instructions`](#low-level-commands) | Print the section `toki setup` adds |

## toki setup

```bash
toki setup                       # asks before writing each file
toki setup --yes                 # writes without asking
toki setup --main develop        # saves the main branch in the config
toki setup --instructions AGENTS.md
```

Writes `.toki/config.toml` and the toki section of `CLAUDE.md` or `AGENTS.md`. A config
already there is kept. A toki section already there is replaced with the current text, so
running `toki setup` again after an upgrade picks up new instructions. With no terminal
and no `--yes`, it only prints what it would write. It never commits.

## toki status

```bash
toki status
```

Reports the repository, main branch, config, where toki keeps its data, the index, the
embedding model and the source folders. Each problem comes with its fix. It changes nothing and calls
no model, so it is safe to run any time.

## toki check

```bash
toki check                              # your work against the main branch
toki check --commits main..my-branch    # one commit against another
```

Checks your work as it stands (committed, uncommitted and untracked, less ignored files)
against the point where your branch left the main branch. It builds that commit's index
first if there is none. It prints the findings, each one facts only (see
[Reading findings](findings.md)), and saves the run under toki's home.

It changes no branch, index or working file: the snapshot of your work is a commit that
nothing points at, which git cleans up later.

A check makes no model call but the local embedder's. The first one in a repository
builds the index and takes minutes, so a coding session should run it in the background. If another toki run is
building the same index, it waits up to `--wait` seconds (2400 by default).

## toki answer

Each finding asks for two answers. The coding agent records its decision, with evidence:

```bash
toki answer f-3c2a --agent --decision keep --evidence 'cart rounds half-up; order truncates'
```

`--decision` is `reuse` (call the existing code), `extract` (move it where both can use
it) or `keep` (keep both). Your own answer is recorded separately:

```bash
toki answer f-3c2a right --changed
toki answer f-3c2a wrong --note 'a guard, not a rule'
```

`right` or `wrong` says whether the finding names a real copy. `--changed` or
`--no-change` says whether it led to a change you approved. An id can be shortened to any
prefix no other finding shares. The answer goes into the latest run that showed the
finding, so it still works after a fix has made the finding go away.

## toki history

```bash
toki history
```

Counts the saved runs and the answers to their findings, and lists the findings nobody has
answered yet. It checks nothing and prints no code.

## toki sweep

```bash
toki sweep                                     # summary of HEAD
toki sweep --rev main --out ~/reports/sweep.json
toki sweep --json > ~/reports/sweep.json
```

Reports the copies and near-copies already present in a whole commit, grouped and ranked:
copies first by size, then near-copies by best cosine. It is report-only, and
nothing judges the groups: you, or a coding session, decide each one by reading the
repository. A large repository can take several minutes.

Code that is copied on purpose, such as a deprecated module kept beside its replacement,
can be declared in `.toki/sweep.toml` at the swept commit, so the sweep leaves it out:

```toml
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]
reason = "the core adapters are removed in v5; their packages replace them"
```

## Low-level commands

- **`toki index`** builds or reuses one commit's index. `check` and `sweep` build the
  index they need by themselves; use `--rebuild` to replace a damaged one.
- **`toki instructions`** prints the section `toki setup` writes into `CLAUDE.md` or
  `AGENTS.md`.

## Global options

These go before or after the command. Not every command takes every option; each
command's `--help` lists the ones it takes.

| Option | Meaning |
|---|---|
| `-C PATH` | Run in the repository at `PATH` |
| `--home DIR` | Where indexes and runs are kept. Default: `$TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki` |
| `--config CONFIG` | A shipped config's name (`v6`) or a TOML file. Default: the repository's `.toki/config.toml`, else `v6` |
| `--main BRANCH` | The main branch. Default: `main` under `[repository]` in `.toki/config.toml`, else the one `origin/HEAD` points at, else `main`, else `master` |
| `--wait SECONDS` | How long to wait for another run's lock |
| `--json` | Print one JSON document instead of text |

Saved runs quote the code they checked, so toki refuses a home inside the repository it
checks.

For every option, output line and exit code, see the guides
[Check a diff](https://github.com/redazzo/toki/blob/main/docs/guides/checking-a-diff.md) and
[Run a sweep](https://github.com/redazzo/toki/blob/main/docs/guides/running-a-sweep.md).
