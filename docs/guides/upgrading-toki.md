---
kind: guide
status: current
updated: 2026-12-28
---

# Upgrade toki on a repository in use

This guide moves a machine, and the repositories it checks, onto a newer toki without a
stretch of checks that fail unnoticed. Use it after every upgrade, and once more for each
older toki that a section below names. Installing and reinstalling the tool is in
[Install toki as a tool](./installing-toki.md), cutting a config version in
[Changing the configuration](./changing-the-configuration.md), and the store and how
builds are keyed in the [pipeline reference](../reference/diff-check-pipeline.md#the-sqlite-store).
This guide gives only the steps.

What carries across an upgrade, and what does not:

- **A store of another schema is refused, never migrated.** Delete it when `toki status`
  says so (step 2); the next runs make the index again
  ([the SQLite store](../reference/diff-check-pipeline.md#the-sqlite-store)).
- **An index is made again by itself when it must.** An upgrade that changes what an index
  holds makes the first `check` or `sweep` make it again, which takes a few minutes; nothing
  to do
  ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 7).
- **Saved runs are not migrated.** `toki history` counts the runs it can read and names the
  rest in one `skipped:` line.

## Before you start

- The toki you run now. For an installed tool, note `toki --version`; the commit it was
  installed from is in any saved run's `run.json`, under `toki_build` (the run folders are
  under the home, in the folder `toki status` names). In a checkout, note
  `git rev-parse HEAD`. The package version changes only at a release, so between releases
  the commit is the version.
- No `toki check`, `sweep` or `index` running on the machine while you upgrade.

## Steps

### 1. Upgrade toki

```bash
curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh
```

Run the install script again, with the answers you gave it before
([Install toki as a tool](./installing-toki.md#1-install-the-tool)). The plain
`uv tool install --reinstall git+https://github.com/redazzo/toki` of earlier versions of
this guide now installs toki without the local model's packages, as does
`uv tool upgrade toki-check` on an install it made, and the next check fails with a message
that names the script.

If it ends with `error: Executable already exists: toki`, the toki you have was installed
before its distribution was renamed `toki-check` (the command is still `toki`). Remove it
with `uv tool uninstall toki`, then run the install again; the home, with its indexes and
saved runs, is untouched.

In a checkout of toki instead: `git pull`, then `uv sync`. If the old toki is listed under
the sections below, follow them as well.

### 2. Run `toki status` in each repository

```bash
cd path/to/repo
toki status
```

It changes nothing. Its first line says `ready`, or how many problems to fix first; each
problem ends with its fix. After an upgrade, look for these:

- **A refused store.** The `index` item quotes the refusal: `… is a toki store of format
  version …, and this toki reads only format version …`, what deleting it loses, and the `rm -f` command that
  deletes it with its `-wal` and `-shm` files. To keep a way back, move the three files
  aside instead (`mv`), and delete them once the new toki is settled.
- **A bad config.** A repository's `.toki/config.toml`, or a config named with `--config`,
  that the new toki reads differently. The message names the file, the key and what is
  accepted ([the TOML file](../reference/configuration.md#the-toml-file)).

### 3. Take the new section

A newer toki may change the section that makes a repository's coding sessions run the
check. In each repository you set up:

```bash
toki setup
```

It replaces the toki section of `CLAUDE.md` or `AGENTS.md` with the current one (or says the
file already holds it), writes the current skills, `toki-check` and
`toki` in `.claude/skills/`, when the file is `CLAUDE.md` (`--no-skill` leaves them out), and keeps an existing
`.toki/config.toml`. Review and commit the change yourself. The rules a session
follows come with each check from the installed toki, so a change to them needs no
`toki setup`.

### 4. Run one check

```bash
toki check
```

When the store was deleted, or what an index holds changed, it first makes the index of the
commit your work is compared with again, which takes a few minutes. A `toki check: warning:` line that names keys "which toki no
longer uses" comes from a config made for an older toki
([below](#across-the-removal-of-the-judge)).

## Check it worked

`toki status` starts `toki status: ready`, and `toki check` prints `none` or its findings as
its first line, not `failed` or `not checked`.

## Undo it

Reinstall the old toki
(`uv tool install --reinstall git+https://github.com/redazzo/toki@<old tag or commit>`; in a
checkout, `git checkout <old commit>`, then `uv sync`). A tag up to `v0.11.0` builds the
distribution under its old name, `toki`, so going back to one from `toki-check` needs
`uv tool uninstall toki-check` first, or the install stops at `Executable already exists`.
The store the new toki made has its
schema, so the old one refuses it: delete it, as `toki status` says, and move back the files
you moved aside in step 2. Checks run since the upgrade lose their events.

## Across the CPU config

On 2026-12-28 toki gained a second shipped default, `v6-cpu`, a smaller embedding model for
a machine with no GPU
([ADR-0048](../decisions/0048-a-machine-with-no-gpu-runs-a-smaller-model-under-a-config-of-its-own.md)).
It changes what runs for a toki installed with the CPU-only torch (the install script's
choice where it finds no NVIDIA card), in a repository with **no** `.toki/config.toml`. Coming
from a toki before it, the same commands there now run under `v6-cpu`, not `v6`:

- **The first check downloads the new model** (about 0.3 GB) and makes a new first index. On
  a machine that cannot reach Hugging Face, each check then fails open, saying it cannot
  load the embedding model, and reports nothing.
- **`toki history` leaves the earlier runs out of its counts**, and names them under "other
  configs, not counted": `toki history --config v6` counts them.
- **To stay on `v6`**: pass `--config v6`, or run `toki setup --config v6`, which writes a
  `.toki/config.toml` with `extends = "v6"`.

A repository whose `.toki/config.toml` already extends `v6` is not changed. The `toki`
skill's text changed too (it no longer names `v6`): run `toki setup` to take it (step 3).

On any machine, two more cases:

- **A config of your own with `version = "v6-cpu"`** is now refused, since that is a shipped
  config's version: every command exits 2, and `toki check` fails open and reports nothing.
  Give it another version, or replace its keys with `extends = "v6-cpu"`.
- **A committed `.toki/config.toml` that extends `v6-cpu`**, as `toki setup` writes on a
  CPU-only install, stops every toki older than this change the same way ("no shipped config
  named 'v6-cpu'"): everyone who uses that repository, CI included, upgrades first. A toki
  pinned with `--ref` stays on its pin until `--ref main` or a newer ref is given.

## Across the second skill

On 2026-12-27, after 0.11.0, `toki setup` gained a second skill, `toki`, for every command but
the check ([ADR-0045](../decisions/0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md)).
Coming from a toki before it:

- **Run `toki setup` in each repository** whose section is in `CLAUDE.md` (step 3), to get
  it. Nothing else changes until then.
- **A skill of your own at `.claude/skills/toki/SKILL.md`** is replaced by `toki setup --yes`;
  without `--yes` it asks first. Rename yours before you run it.
- **`toki setup --json` lists both skills**, in `files` or `left_out`.

## Across the end of the user's review

On 2026-12-26, in 0.11.0, toki stopped asking the user to review findings: the coding session
decides each one and makes any change it calls for without asking
([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)). Coming from a toki before it:

- **Run `toki setup` in each repository** (step 3), to take the new section and skill. Until
  then the old section still tells sessions to list every finding and to wait for the user's
  yes, against the rules the check prints.
- **To keep a yes before changes in one repository,** say so in its own instruction file,
  outside the toki section, which `toki setup` replaces: the rules tell a session to follow
  the repository's own.
- **`toki history` no longer lists the findings not yet answered.** `--json` still does, in
  `not_yet_read`.

## Across the least-surprise release

On 2026-12-21, in 0.10.0, toki's messages and usage were made to fit least surprise (the
[record](../records/2026/2026-12-20-toki-least-surprise/README.md)). Coming from a toki
before it:

- **Run `toki setup` in each repository** (step 3), to take the reworded section and skill.
- **The user's answer is `copy` or `not-copy`**: `toki answer FINDING copy|not-copy`.
  `right` and `wrong` are still taken and mean the same. Asked after a list of the agent's
  decisions, "is each right?" was read as "is the agent right?", so the rules now ask "is it
  a real copy or re-write?". Saved answers and `--json` keys are unchanged. If a past
  "right" meant agreement with the agent rather than a real copy, record the finding again
  with `not-copy`.
- **Exit codes and refusals:** no repository exits 2 in every command but `check`; Ctrl-C
  exits 130; an option a command does not take is refused before or after it. A script that
  reads exit codes must allow for them.
- **`toki history --json` names a config by what it sets:** `config` and each
  `other_configs[].config` read like `v6 with source_roots = ["src"]`, where they read
  `v6 with overrides <12 hex digits>`. Runs are grouped as before. A script that compares
  the string must take the new form.

## Across the decision rules from the tool

On 2026-12-20 the decision rules moved out of the section `toki setup` writes: `toki check`
prints them after its findings, and the section is about 20 lines that say when to run the
check and to follow those rules
([ADR-0042](../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)).
Coming from a toki before it:

- **Run `toki setup` in each repository** (step 3). It replaces the long section in place
  with the short one, and with `CLAUDE.md` offers the skill. Until then, a session reads the
  rules twice, in the old section and after the check's findings; they ask the same, so
  nothing breaks.
- **Upgrade every machine that runs the sessions.** A toki before it, reading the new short
  section, prints findings with no rules after them, and has no `toki instructions
  --decide`. The section tells the session to say so in its report; upgrade that toki.
- **`toki setup --json`'s `files[].action` has two more values**, `rewrite` (the skill
  replaced whole) and `current` (the skill already the shipped text): a script that reads
  them must allow for them. `toki check --json` is unchanged.

## Across base lines in findings

On 2026-12-18 a finding began to say where each side is in the base commit
([ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md), amendment).
Coming from a toki before it:

- **Run `toki setup` in each repository** (step 3). The old section tells a session to give
  `git log -L` the printed lines, which are the wrong ones for code the branch changed.
- **`--json` findings gain `new_base` and `match_base`**, and the text's `new:` and `match:`
  lines may end in `(base 43-60)`, `(base 43-60 alpha)` or `(all lines new)`: a script that
  reads those lines must allow for it. From 2026-12-19 each base place has a `symbol` too,
  and every other line number in a finding is the checked tree's: a match the work did not
  touch, in a file it changed, no longer gives the base commit's lines there. Saved runs,
  finding ids, the store and the index need nothing.

## Across the removal of the judge

On 2026-12-14 the LLM judge was removed: a finding states facts and the coding session
decides it ([ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md)).
Coming from a toki before it:

- **Findings have no verdict.** `toki check` prints each finding's id with `proof` or
  `cosine <score> (<model>)`, a `compared with` line names the base commit and config, and
  every finding is printed; `--json` findings lose `verdict`, `confidence`,
  `proposed_change`, `reasoning`, `scope` and `delivery`. Run `toki setup` in each
  repository (step 3), so that its sessions read the new findings.
- **`v6` is the default.** It is `v5` without the judge's keys, with `v5`'s cut and
  embedder. A repository whose `.toki/config.toml` extends `v2` to `v5` keeps working; move
  it to `v6` by changing `extends`, and its next check makes a `v6` index. A judge key in any config
  (`judge_backend`, `judge_model`, `prompt_version`, `judge_effort`, `enabled_verdicts`,
  `sweep_judge_budget`, `alignment_threshold`) is ignored, and one warning names it; delete
  the lines a repository's own file sets
  ([judge keys](../reference/configuration.md#judge-keys)).
- **No `claude` CLI or API key is needed**, and `toki status` reports no judge. No command
  sends code to a model.
- **The store keeps its schema.** Its cached verdicts stay unread; nothing to delete.
  Saved runs stay readable: `toki history` counts their answers as before.

## Across the command-line redesign

On 2026-12-06 the commands were redesigned for everyday use
([ADR-0021](../decisions/0021-command-line-for-everyday-use.md),
[ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md)). Coming from a toki
before it:

- **`toki review` is now `toki check`**, and `toki review --tally` is `toki history`.
  `toki review` is an unknown command and exits 2, so a coding session whose instructions
  still name it is not checked: run `toki setup` in each repository (step 3).
- **No command takes a data directory or the repository as an argument.** `--data`,
  `index`'s and `sweep`'s repository argument and `index --if-missing` are gone. Every
  command works on the repository it runs in, or the one `-C PATH` names, and keeps its data
  under the home ([What a run saves](./checking-a-diff.md#what-a-run-saves)). Reuse is the
  default; `toki index --rebuild` forces a build.
- **`toki check --base A --head B --data DIR --out FILE` is now
  `toki check --commits A..B`**, and the findings go into the run folder it saves. `check`
  and `sweep` build the index they need, so `toki index` before them is not needed.
- **Exit code 3 is gone.** A commit with nothing to index is reported and exits 0.
- **Output is text.** Every command prints readable text; `--json` prints one JSON
  document, its outcome in `status`.
- **The store is refused.** The store a toki before the redesign made, under
  `~/.local/share/toki/<repo>-<hash>/data/` or a data directory of your own, has an older
  schema: delete it as step 2 says. A data directory you named with `--data` is no longer
  read at all; delete it too. Runs saved by `toki review` are not migrated.

## Across the move to an installed tool

On 2026-12-05 toki became a tool of its own
([record](../records/2026/2026-12-05-toki-stand-alone.md)). Coming from a toki before it:

- **The config files moved** from `config/vN.toml` into the package. Pass `--config vN`
  instead of a path to them, or leave `--config` out: the default is the repository's
  `.toki/config.toml`, else the default shipped config (`v6` now, or `v6-cpu` with the CPU-only torch). The experiment logs keep the old paths as they were run.
- **`scripts/review.py` is gone.** Replace a repository's instruction that names it with
  `toki setup` (step 3).

## Across the rename to toki

The project was called yotadiff until 2026-12-05
([ADR-0018](../decisions/0018-rename-yotadiff-to-toki.md)). The old names are no longer
read, and nothing says so: a sweep or a module map ignores its old file. Coming from
yotadiff, with nothing running:

1. In each target repository that has one, `git mv .yotadiff .toki` (for `modules.toml` and
   `sweep.toml`).
2. Set `TOKI_LIVE=1` wherever `YOTADIFF_LIVE=1` was set.
3. Delete the old home, `~/.local/share/yotadiff`: its stores have an older schema, so
   toki would refuse them, and its runs are not counted.

## Troubleshooting

### "… is a toki store of format version …, and this toki reads only format version …"

The store was made by another version of toki, older or newer. Delete it with the command
the message gives (step 2), or go back to the toki that made it (Undo it).

### "toki: error: argument COMMAND: invalid choice: 'review' …"

A command or a repository's instructions still name `toki review`, which is now
`toki check`. (A toki of version 0.7.1 or before printed "toki: `toki review` is now `toki
check`, …" instead.) Run `toki check` (or
`toki history` for `--tally`), and `toki setup` in the repository to replace its section.

### "toki <command>: bad config: …"

A config the new toki reads differently. Fix the key the message names, or name another
config with `--config`.

### "toki <command>: error: unrecognized arguments: …"

A command line from before the redesign: `--data`, `--if-missing`, `--base`, `--head` or a
repository argument. It exits 2. Use the commands in
[Across the command-line redesign](#across-the-command-line-redesign).

## Related docs

- [Install toki as a tool](./installing-toki.md) — installing and upgrading the command
- [Checking a diff](./checking-a-diff.md) — `toki check`, `toki history` and `toki setup`
- [Changing the configuration](./changing-the-configuration.md) — cutting a new config
  version
- [Pipeline reference](../reference/diff-check-pipeline.md#the-sqlite-store) — the store and
  its one schema
