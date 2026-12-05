---
kind: guide
status: current
updated: 2026-12-05
---

# Run a sweep for copies and near-copies

This guide lists the copies and near-copies already in a whole TypeScript repository at one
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

- The same setup as [checking a diff](./checking-a-diff.md#before-you-start): uv, this
  repository's dependencies (`uv sync`) and the `claude` CLI, logged in.
- The judge sends the repository's code to Claude. Both judges are cleared for any repository
  a Claude coding agent works on, under the account's accepted terms
  ([ADR-0007](../decisions/0007-claude-judges-for-any-target.md), as
  [ADR-0020](../decisions/0020-judge-clearance-names-no-harness.md) amends it). Before you
  sweep any other repository by hand, decide yourself that its code may go to Anthropic
  under that account: toki cannot check it.
  Write the report of a non-public repository outside this working tree
  ([ADR-0014](../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)).
- A judged run takes time: hono's 98 judge calls took about 8 minutes. The run judges at most
  `sweep_judge_budget` pairs (300 by default).

## Steps

Run every command from this repository's root.

### 1. Decide the scope

The sweep looks at the functions and blocks of the build that meet the statement floors, lie
under a `source_roots` entry at any depth, and match no `exclude_globs` entry. If the
repository holds code you do not want swept (docs, examples, benchmarks), add globs for it in
a new config version, as [changing the configuration](./changing-the-configuration.md) says:
a changed value needs a new `version`, and the build is looked up by that version. The
[hono run's config](../../experiments/configs/v1-sweep-hono.toml) is `src/toki/configs/v1.toml` plus
five such globs.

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

### 3. Index the commit

```bash
uv run toki index path/to/repo --rev main --data .toki/myrepo-v2 --config v2
```

As in [checking a diff](./checking-a-diff.md#2-index-the-base-commit). A build already made
for a check serves the sweep too, if it was made under the same config version.

### 4. Run the sweep

```bash
uv run toki sweep path/to/repo --rev main --data .toki/myrepo-v2 \
    --config v2 --out /path/outside/this/tree/sweep.json
```

It prints nothing on success and exits 0. When the budget stopped judging before the end of
the queue, it says so on stderr.

### 5. Read the report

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
fields. `judged_groups` equal to `queue` means every group was judged; `skipped_groups`
counts those the budget skipped, and `failed_calls` the judge calls that failed. A second run
on the same build makes no judge call for a pair already judged: its verdicts come from the
verdict cache (`"cached": true`).

## Troubleshooting

### "toki sweep: load_index: no index of --rev … under config …"

The data directory holds no build of that commit under this config version. Run step 3 with
the same `--config`.

### "toki sweep: sweep_file: .toki/sweep.toml: …"

The deliberate-copies file is malformed: the message names the entry and what is wrong.
Fix it and commit; the sweep reads it at the swept commit.

### "toki sweep: no function in scope of … built; check source_roots …"

The build holds units of that level, but none lies under a `source_roots` entry (or all
fall under the statement floors or `exclude_globs`), so the report is empty for it. A
repository whose code sits in `lib/` or `packages/` needs that root in a new config version
(step 1).

### "toki sweep: judged … of … groups; … left unjudged by sweep_judge_budget"

A group whose uncached pairs did not fit in what was left of `sweep_judge_budget` was
skipped, and listed under `unjudged`; the sweep went on with the groups after it that fit.
Run the sweep again to judge further, with a bigger budget in a new config version; cached
pairs cost no call.

### "toki sweep: … of … judge calls failed"

Those pairs are unjudged, and each failure is a `FailureEvent` (step `judge`) in the store,
its message starting with the pair's label. With "judging stopped after 3 failed calls in a
row", the judge is likely down or out of quota, and the groups not yet judged are
`unjudged`. When every call failed, the sweep still writes its report but exits 1. Fix the
judge (for the `cli` backend, check that `claude` is logged in) and run again; pairs already
judged come from the cache.

## Related docs

- [Check a diff](./checking-a-diff.md) — the data directory, indexing and the judge setup
- [The sweep design](../backlog/sweep-design.md) — the layers not built (containers) and why
