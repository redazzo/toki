---
kind: guide
status: current
updated: 2026-12-27
---

# Run a sweep for copies and near copies

This guide lists the copies and near copies already in a whole TypeScript or Python repository at one
commit, with `toki sweep`. The sweep is report-only: it reads the report to a person or a
coding session, which decides each group, and changes nothing
([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)). Nothing judges the groups. How it groups and ranks is in
the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy),
its settings in [configuration.md](../reference/configuration.md), the deliberate-copies file
in [the sweep file](../reference/diff-check-pipeline.md#the-sweep-file) and the report's fields
in [the sweep report](../reference/diff-check-pipeline.md#the-sweep-report). This guide gives
only the steps. A Claude Code session has them in short in the `toki` skill `toki setup`
writes ([Add the check to a repository](./checking-a-diff.md#add-the-check-to-a-repository)).

## Before you start

- toki [installed as a tool](./installing-toki.md).
- The report quotes no code, but names files and functions: write the report of a non-public
  repository outside every repository, this one included
  ([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 8).

## Steps

Run every command from inside the repository to sweep, or name it with `-C PATH`.

### 1. Decide the scope

The sweep looks at the functions and blocks of the commit's index that meet the statement
floors, lie under a `source_roots` entry at any depth, and match no `exclude_globs` entry.
`toki status` shows how many of the files at `HEAD` lie under the source folders. To name
the repository's source folders, set `source_roots` in its `.toki/config.toml` (`toki setup`
writes one with the folders it finds;
[the repository's own config](../reference/configuration.md#the-repositorys-own-config)).
To leave out code you do not want swept (docs, examples, benchmarks), add globs to
`exclude_globs`: that changes what is indexed, so it needs a config with a `version` of its
own, which makes its own index, as
[changing the configuration](./changing-the-configuration.md) says. The
[hono run's config](../../experiments/configs/v1-sweep-hono.toml) is `src/toki/configs/v1.toml`
plus five such globs.

For one sweep of another scope, leave the repository's config as it is: change a copy of it
outside the repository and name it with `--config` on `toki status`, to see what it covers,
and on `toki sweep`. A copy that changes only `source_roots` uses the same index. One with a
`version` of its own makes another: give that sweep `--home <temporary folder>`, so that the
index does not stay among the repository's, and delete the folder when you are done.

### 2. Declare the deliberate copies, if there are any

Code kept in two places on purpose (a deprecated module beside its successor) is reported on
every run unless declared. In the swept repository, commit `.toki/sweep.toml`:

```toml
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]
reason = "the core adapters are removed in v5; their packages succeed them"
```

The sweep reads the file at the swept commit, so it must be committed there. A pair whose two
files match two different globs of one entry is left out, and the report counts what each
entry left out.

### 3. Run the sweep

```bash
toki sweep --rev main --out /path/outside/any/repository/sweep.json
```

`--rev` defaults to `HEAD`. The sweep reads that commit only: uncommitted work is not in it,
so commit it first, or run `toki check` on it
([backlog](../backlog.md#toki-sweep-says-nothing-of-uncommitted-work)). When the commit has
no index under the config, the sweep makes it first and says so on stderr (`toki sweep:
making an index of main, which can take a few minutes`); an index a check already made for
that commit and config serves the sweep too.
It prints a summary, its first line the number of groups of copies to look at; without
`--out` the summary is all you get, and with `--json` the report itself goes to stdout.
Warnings go to stderr ([Troubleshooting](#troubleshooting)). The summary's lines and the
exit codes are in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy).

### 4. Read the report

Open `sweep.json`. `groups` lists every group left after the deliberate copies and the
suppression list, copies first by size, then near copies by best cosine. Each group names its
members, and each pair its two functions or blocks and their cosine. The order says nothing about which
groups matter: on redis-py, where a sweep lists hundreds of groups, three of the four copies it
listed that its maintainers later merged, kept or fixed on one side came 250 or more groups down
([sweep usefulness experiment](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#question-2-recall-x2)),
so do not stop at the top. Treat the groups as leads: an agent panel, which the user counted as the audit
([ADR-0041](../decisions/0041-precision-audits-by-a-person-or-an-agent-panel.md), decision 6) although it predates the panel rules, found 62 of a sample of
100 groups right, all 17 sampled copy groups among them, and 28 wrong
([the sample](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#question-3-precision-x3)).
Read both sides of a group in the
repository and decide whether they do one job and whether one side has changed without the
other (`git log -L`), as the check's findings are decided, before you merge them. A
coding session decides and acts on its own judgement, as it does on a check's findings
([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md), decision 7).

Start from `roll_up` when `groups` is long. Its `findings` merge the groups whose code
nests (a whole function and the blocks inside it), most groups first: such
groups are likely one problem, so read them together and check that before you fix them as
one. Its `places` name the files that hold several findings: one refactor there may settle
them all. The roll-up uses no model, and it does not join one shape of code repeated in
unrelated places; spot those yourself.

## Check it worked

The report starts with `"status": "ok"`, the commit, the config version and the embedding
model, then `in_scope` and `built`: a level with units built but none in scope is swept for
nothing ([Troubleshooting](#troubleshooting)). Every field is in
[the sweep report](../reference/diff-check-pipeline.md#the-sweep-report).

## Troubleshooting

### "toki sweep: .toki/sweep.toml: …"

The deliberate-copies file is malformed: the message names the entry and what is wrong.
Fix it and commit; the sweep reads it at the swept commit.

### "toki sweep: none of the … indexed is under the source folders the config names (…), …"

The index holds functions or blocks, but none lies under a `source_roots` entry, so none of
that level was swept. Name the repository's source folders in `source_roots`, in its
`.toki/config.toml` (step 1).

### "toki sweep: nothing to sweep: … has no function large enough to index in a file toki reads …"

The commit holds no function the index keeps in a TypeScript or Python file (tests and
generated or vendored files are left out), so there is nothing to compare. Sweep another commit with `--rev`.

### "toki sweep: cannot write … (…); give --out a path you can write"

The report could not be written where `--out` says. It is still printed, and the sweep exits
1. Give a path you can write, outside every repository.

## Related docs

- [Check a diff](./checking-a-diff.md) — the home and the index
- [Changing the configuration](./changing-the-configuration.md) — a config with a version of
  its own
- [The sweep design](../backlog/sweep-design.md) — the layers not built (containers) and why
