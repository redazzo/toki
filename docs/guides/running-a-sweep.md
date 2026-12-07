---
kind: guide
status: current
updated: 2026-12-06
---

# Run a sweep for copies and near-copies

This guide lists the copies and near-copies already in a whole TypeScript or Python repository at one
commit, with `toki sweep`. The sweep is report-only: it reads the report to a person or a
coding session and changes nothing
([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md)). How it
groups, judges and ranks is in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy),
its settings in [configuration.md](../reference/configuration.md), the deliberate-copies file
in [the sweep file](../reference/diff-check-pipeline.md#the-sweep-file) and the report's fields
in [the sweep report](../reference/diff-check-pipeline.md#the-sweep-report). This guide gives
only the steps.

## Before you start

- toki [installed as a tool](./installing-toki.md) and the `claude` CLI logged in, as for
  [checking a diff](./checking-a-diff.md#before-you-start).
- The judge sends the repository's code to Anthropic: check the repository is cleared for
  that ([where code leaves the machine](../reference/architecture.md#where-code-can-leave-the-machine)).
  Write the report of a non-public repository outside every repository, this one included
  ([ADR-0014](../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)).
- A judged run takes time: hono's 98 judge calls took about 8 minutes. The run judges at most
  `sweep_judge_budget` pairs (300 by default).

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
own, which builds its own index, as
[changing the configuration](./changing-the-configuration.md) says. The
[hono run's config](../../experiments/configs/v1-sweep-hono.toml) is `src/toki/configs/v1.toml`
plus five such globs.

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

`--rev` defaults to `HEAD`. When the commit has no index under the config, the sweep builds
it first and says so on stderr (`toki sweep: building an index of main, which can take a few
minutes`); an index a check already built for that commit and config serves the sweep too.
It prints a summary, its first line the number of groups of copies to look at; without
`--out` the summary is all you get, and with `--json` the report itself goes to stdout.
Warnings go to stderr ([Troubleshooting](#troubleshooting)). The summary's lines and the
exit codes are in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy).

### 4. Read the report

Open `sweep.json`. `delivered` lists the groups with a pair judged `reuse_existing` or
`extract_shared`, copies first by size, then near-copies by best cosine. Each pair gives the
judge's reasoning and proposed change. Treat them as leads: no precision figure stands
behind the report yet (ADR-0015, decision 6). Check that the two copies really mean the same
thing before you merge them. `intentional` lists copy groups the judge called deliberate,
and `unjudged` the groups no verdict covers.

Start from `roll_up` when `delivered` is long. Its `findings` merge the groups whose
confirmed code nests (a whole function and the blocks inside it), most groups first: such
groups are likely one problem, so read them together and check that before you fix them as
one. Its `places` name the files that hold several findings: one refactor there may settle
them all. The roll-up uses no model, and it does not join one shape of code repeated in
unrelated places; spot those yourself.

## Check it worked

The report's head, from the hono run
([log](../../experiments/logs/2026-11-30-sweep-step2-hono.md)):

```json
{
  "commit": "92f4a6f5734a646bb97398759486a290e12b0422",
  "config_version": "v1-sweep-hono",
  "in_scope": {"function": 311, "block": 713},
  "queue": 67,
  "judged_groups": 67,
  "calls": 98,
  "left_out": 26
}
```

That run predates the report's `built`, `skipped_groups`, `failed_calls` and `judge_stopped`
fields. `judged_groups` equal to `queue` means every group was judged; a second run on the
same index takes its verdicts from the cache and makes no judge call for them. Every field is
in [the sweep report](../reference/diff-check-pipeline.md#the-sweep-report).

## Troubleshooting

### "toki sweep: .toki/sweep.toml: …"

The deliberate-copies file is malformed: the message names the entry and what is wrong.
Fix it and commit; the sweep reads it at the swept commit.

### "toki sweep: none of the … indexed is under the source folders the config names (…), …"

The index holds functions or blocks, but none lies under a `source_roots` entry, so none of
that level was swept. Name the repository's source folders in `source_roots`, in its
`.toki/config.toml` (step 1).

### "toki sweep: … groups left unjudged: a sweep makes at most … judge calls; …"

A group whose uncached pairs did not fit in what was left of `sweep_judge_budget` was
skipped, and listed under `unjudged`; the sweep went on with the groups after it that fit.
Run the sweep again to judge further, after raising `sweep_judge_budget` in the
repository's `.toki/config.toml`; cached pairs cost no call.

### "toki sweep: … of … judge calls failed; the last: …"

Those pairs are unjudged; the message ends with the last failure's reason. With "so judging
stopped after 3 failures in a row", the judge is likely down or out of quota, and the groups
not yet judged are `unjudged`. When every call failed, the first line says
`toki sweep: every judge call failed (…), so nothing was judged: …`; the sweep still writes
its report, with the reason in `judge_error`, and exits 1. Fix the judge (for the `cli`
backend, run `claude -p hello` to see whether Claude Code works and is signed in) and run
again; pairs already judged come from the cache.

### "toki sweep: nothing to sweep: … has no function large enough to index in a file toki parses …"

The commit holds no function the index keeps in a TypeScript or Python file (tests and
generated or vendored files are left out), so there is nothing to compare. Sweep another commit with `--rev`.

### "toki sweep: cannot write … (…); give --out a path you can write"

The report could not be written where `--out` says. It is still printed, and the sweep exits
1. Give a path you can write, outside every repository.

## Related docs

- [Check a diff](./checking-a-diff.md) — the judge setup, the home and the index
- [Changing the configuration](./changing-the-configuration.md) — a config with a version of
  its own
- [The sweep design](../backlog/sweep-design.md) — the layers not built (containers) and why
