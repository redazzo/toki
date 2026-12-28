# Commands

Run toki inside a Git repo, or target one with `-C PATH`. Running `toki` with no arguments
prints a quick-start guide, and `--help` on any subcommand includes examples and exit codes.
Every command but `toki instructions` outputs human-readable text by default, or a single
JSON document with `--json`.

| Command | Description |
|---|---|
| [`toki setup`](#toki-setup) | Writes the repo's config, the toki section, and two optional Claude Code skills |
| [`toki status`](#toki-status) | Shows active config, index status, and any issues with fixes |
| [`toki check`](#toki-check) | Checks your current diff against the indexed codebase |
| [`toki answer`](#toki-answer) | Logs an agent's decision or your own verdict on a finding |
| [`toki history`](#toki-history) | Summarizes saved runs and recorded answers |
| [`toki sweep`](#toki-sweep) | Surfaces existing copies and near copies in a commit |
| [`toki index`](#low-level-commands) | Makes, reuses or replaces a commit's index |
| [`toki instructions`](#low-level-commands) | Prints the toki section `toki setup` writes, or the rules |

## toki setup

```bash
toki setup                          # prompts before writing each file
toki setup --yes                    # writes every file without prompting
toki setup --main develop           # sets the main branch in a new config
toki setup --instructions AGENTS.md # puts the toki section in AGENTS.md
toki setup --no-skill               # skips the Claude Code skills
```

Creates `.toki/config.toml` and adds the toki section to `CLAUDE.md` or `AGENTS.md`: about
20 lines telling agents when to run `toki check` and to follow the rules it prints. With
`CLAUDE.md`, it also offers two Claude Code skills in `.claude/skills/`: `toki-check` runs the
check and follows those rules, and `toki` covers the other commands, with the steps of a
sweep. Neither holds rules of its own, and neither is offered for `AGENTS.md`. If a config already exists, it's left untouched (and `--main` or `--config`
is not applied to it, as the summary says); an existing toki section or toki skill is replaced
with the latest text so upgrades stay in sync.

Which file gets the section: the one `--instructions` names, else whichever of `CLAUDE.md`
and `AGENTS.md` the repo has, else, if it has both, the one already holding a toki section.
Only when that leaves both or neither does it ask which; that question just picks the file.
Every file then gets its own `[y/N]` question saying whether it will be created, have the
section added, or have its section replaced (losing any edits made to that section). An
answer it doesn't take is asked again, listing the answers it takes.

With no terminal, or with `--json`, and no `--yes`, it asks no one and prints what it would
write without modifying anything. `--config` names the shipped config the new file extends
(`v6` by default, or `v6-cpu` where toki is installed with the CPU-only torch), not a file path. It ends with a line for each file it didn't write and
why, the next step, and the checks of `toki status`. It never commits: commit
`.toki/config.toml`, the section and the skills yourself, so every clone has them. Nothing
needs adding to `.gitignore`, since toki keeps its indexes and runs outside the repo by
default, and ignores its own folder if you put its home inside.

## toki status

```bash
toki status
toki status -C ~/code/shop
```

Prints the target repo, main branch, active config and its source, toki's home (the folder
outside the repo where it keeps indexes and saved runs, with this repo's own folder in it)
and its indexes, embedding model status, and how many files fall under your `source_roots`.
On a new machine it says the model is not downloaded yet and no index is made yet: the
first check or sweep does both.
If your config names a hosted embedding service, it also shows the service's host and
address, the environment variable your key is read from (and whether it's set), and the
token limit in use. Every detected issue includes a suggested fix. Read-only, offline, and
safe to run anytime.

## toki check

```bash
toki check                         # the work on your branch, committed or not
toki check --main develop          # the same, for a branch cut from develop
toki check --commits HEAD~1..HEAD  # the last commit, against the one before it
```

Snapshots all work on your branch (committed, unstaged, and untracked—excluding gitignored
files) and compares it against the commit where your branch left the main branch, which its
second line names (`compared with <commit>, where your branch left main, …`). Makes that
commit's index on demand if needed, prints verifiable findings
([Reading findings](findings.md)), and saves the run in toki's home. When there are
findings, the output ends with the rules: how the agent should decide each finding, record
its decision, and report.
They ship with toki, so they're always as current as the installed version; `--json` output
never includes them.

It never modifies your branches, index, or working tree (the snapshot is a dangling commit
that git garbage-collects later).

Under the shipped configs, `toki check` only runs the local embedding model. If your config
names a [hosted embedding service](configuration.md#hosted-embeddings) instead, the check
tells you which one before it sends any code. Because the first run makes the index and
takes a few minutes (later checks take under a minute, 5–11 seconds in our trials), coding
agents should run it in the background. If another toki process is already making the same
index, `toki check` waits up to `--wait` seconds (default: `2400`, 40 minutes).

`--commits A..B` compares commit B with commit A as given, with no snapshot; the main branch
plays no part, so `--main` with it is refused (exit 2).

## toki answer

Each finding can record two answers: the agent's decision and your verdict.

Agents log their decision and supporting evidence like this:

```bash
toki answer f-3c2a --agent --decision keep --evidence 'src/cart.ts:14 rounds half-up; src/order.ts:32 truncates'
```

Valid `--decision` values are `reuse` (call the existing code), `extract` (move shared logic
to a common module), or `keep` (leave both as-is).

You can record your own verdict separately; nothing waits for it:

```bash
toki answer f-3c2a copy --changed
toki answer f-3c2a not-copy --note 'a guard, not a rule'
```

- `copy` / `not-copy`: Whether the finding is a genuine clone or re-implementation (regardless
  of whether you chose to refactor it). Your answer needs one of the two. `right` and `wrong`,
  the words before 0.10.0, are still taken.
- `--changed` / `--no-change`: Whether the finding led to an approved code change.
- `--planted`: Marks a clone intentionally introduced as a test, which `toki history` then
  leaves out. No later answer takes it back: edit the run's `answers.json` by hand.

Any other field you leave out keeps what an earlier answer gave it; one you give again
replaces it, and the output shows the old value. You can abbreviate any finding ID to a
unique prefix. Answers attach to the latest run that reported the finding (so they still
work after you fix the code); pass `--run` to target an older run. Use the same `-C` and
`--home` as the check.

## toki history

```bash
toki history
toki history --config v1
```

Aggregates all saved `toki check` runs for the current repo and config: total runs (and how
many failed), branches, findings shown, and how many you answered, marked `copy`, and acted
on. `--json` also lists the findings you haven't answered. Read-only and
prints no source code. Runs from other configs are listed by name but excluded from counts:
after `toki setup` writes a config naming your `source_roots`, earlier runs made under plain
`v6` are counted by `toki history --config v6`.

Saved runs are never deleted by toki; each is a small folder under the repo's folder in the
home, which `toki status` names. Delete old ones by hand if you no longer want them counted.

## toki sweep

```bash
toki sweep                                     # sweep HEAD; print text summary
toki sweep --rev main --out ~/reports/sweep.json
toki sweep --json > ~/reports/sweep.json
```

Runs an all-pairs comparison across a single commit and groups the results: exact copy groups
first (largest to smallest), then near-copy groups (highest to lowest max cosine). Makes the
commit's index on demand or reuses an existing one from `toki check`, and, like a check,
names a [hosted embedding service](configuration.md#hosted-embeddings) before sending any
code. Strictly report-only. It sweeps a commit, so uncommitted work is not in it: commit it first,
or run `toki check`. `--out -` writes a file named `-`; for the report on stdout, use
`--json`.
Unlike `toki check`, a sweep has no time budget and does not fail open—config errors halt the
run immediately with a fix message.

To exclude intentional duplication, declare it in `.toki/sweep.toml` at the swept commit. See
[Sweeping a repository](sweep.md) for details.

## Low-level commands

- **`toki index`**: Makes or reuses an index for a commit (`--rev`, default `HEAD`). Both
  `check` and `sweep` handle this automatically, but you can use `--rebuild` to replace a
  damaged index. `toki index --rev main` makes the index of main's tip ahead of time; a
  check uses it when your branch was cut from that commit. With a
  [hosted embedding service](configuration.md#hosted-embeddings), it names the service
  before sending any code.
- **`toki instructions`**: Prints the toki section that `toki setup` puts in `CLAUDE.md` or
  `AGENTS.md`. With `--decide`, it prints the rules that `toki check` prints after its
  findings instead. It takes no `--json`.

## Common options

A flag can go before or after the subcommand, but only for a command that takes it: one the
command doesn't use is refused either way (exit 2). Check `<command> --help` to see which
flags a specific command accepts. A long option may be shortened to any unique start
(`--json` as `--js`); `--version` goes before the subcommand (`toki --version`). A relative
path given to `--config`, `--out` or `--home` is read from where you run toki, not from
`-C`.

| Option | Description |
|---|---|
| `-C PATH` | Run in the repository at `PATH`. |
| `--home DIR` | toki's home: the folder for indexes and saved runs. Default: `$TOKI_HOME`, then `$XDG_DATA_HOME/toki`, then `~/.local/share/toki`. |
| `--config CONFIG` | A shipped config's name (`v6`) or path to a TOML file. Default: `.toki/config.toml`, then `v6` (`v6-cpu` with the CPU-only torch). |
| `--main BRANCH` | The main branch. Default: `[repository].main` in `.toki/config.toml`, then `origin/HEAD`, then `main`, then `master`. |
| `--wait SECONDS` | How many seconds to wait while another toki makes or prunes the index. Default: `2400` (40 minutes). |
| `--json` | Output a single JSON document instead of text. |

Saved runs quote source code. A `--home` directory inside the repo being checked is
allowed: toki writes a `.gitignore` into its folder there, so git ignores it (`git add -f`
still adds it, and `git clean -x` deletes it).

## Exit codes

Every command but `toki check` follows one rule: `0` done; `1` it started and could not
finish; `2` what it was given is wrong (the command line, the config, the home, or no
repository there); `130` stopped by Ctrl-C. `toki check` exits `0` after any valid command
line, even when the check failed, so it never blocks a coding session; only a bad command
line or home gives `2`. `toki status` and `toki setup` report a bad config or home with the
rest of their output and still exit `2`, even where their JSON `status` reads `problems` or
`ok`. Each command's `--help` lists its own.

For every flag, output line, and exit code, see
[Check a diff](https://github.com/redazzo/toki/blob/main/docs/guides/checking-a-diff.md) and
[Run a sweep](https://github.com/redazzo/toki/blob/main/docs/guides/running-a-sweep.md).
