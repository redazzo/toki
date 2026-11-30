---
kind: guide
status: current
updated: 2026-11-30
---

# Run a sweep for copies and near-copies

This guide lists the copies and near-copies already in a whole TypeScript repository at one
commit, with `yotadiff sweep`. The sweep is report-only: it reads the report to a person or a
coding session and changes nothing
([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md)). How it
groups, judges and ranks is in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy),
its settings in [configuration.md](../reference/configuration.md), the deliberate-copies file
in [the sweep file](../reference/diff-check-pipeline.md#the-sweep-file) and the report's fields
in [the sweep report](../reference/diff-check-pipeline.md#the-sweep-report). This guide gives
only the steps.

## Before you start

- The same setup as [checking a diff](./checking-a-diff.md#before-you-start): uv, the
  `models` group (`uv sync --group models`) and the `claude` CLI, logged in.
- The judge sends the repository's code to Claude. Both judges are cleared for any repository
  the coding agent works on ([ADR-0007](../decisions/0007-claude-judges-for-any-target.md)).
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
[hono run's config](../../experiments/configs/v1-sweep-hono.toml) is `config/v1.toml` plus
five such globs.

### 2. Declare the deliberate copies, if there are any

Code kept in two places on purpose (a deprecated module beside its successor) is reported on
every run unless declared. In the swept repository, commit `.yotadiff/sweep.toml`:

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
uv run yotadiff index path/to/repo --rev main --data .yotadiff/myrepo-v1 --config config/v1.toml
```

As in [checking a diff](./checking-a-diff.md#2-index-the-base-commit). A build already made
for a check serves the sweep too, if it was made under the same config version.

### 4. Run the sweep

```bash
uv run yotadiff sweep path/to/repo --rev main --data .yotadiff/myrepo-v1 \
    --config config/v1.toml --out /path/outside/this/tree/sweep.json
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

`judged_groups` equal to `queue` means the budget reached the end of the queue. A second run
on the same build makes no judge call for a pair already judged: its verdicts come from the
verdict cache (`"cached": true`).

## Troubleshooting

### "yotadiff sweep: load_index: no index of --rev … under config …"

The data directory holds no build of that commit under this config version. Run step 3 with
the same `--config`.

### "yotadiff sweep: sweep_file: .yotadiff/sweep.toml: …"

The deliberate-copies file is malformed: the message names the entry and what is wrong.
Fix it and commit; the sweep reads it at the swept commit.

### "yotadiff sweep: judged … of … groups within sweep_judge_budget"

The queue held more uncached pairs than `sweep_judge_budget`. The groups after the stop are
listed under `unjudged`. Run the sweep again to judge further, with a bigger budget in a new
config version; cached pairs cost no call.

## Related docs

- [Check a diff](./checking-a-diff.md) — the data directory, indexing and the judge setup
- [The sweep design](../backlog/sweep-design.md) — the layers not built (containers) and why
