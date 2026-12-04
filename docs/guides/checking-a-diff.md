---
kind: guide
status: current
updated: 2026-12-05
---

# Check a diff for duplicated code

This guide indexes a TypeScript repository at a base commit and checks a branch's diff
against it under `config/v2.toml`: the phase-1 configuration (`config/v1.toml`) with hash
proof on. Use it to run yotadiff by hand
on a real change. The commands and their flags are in the [README](../../README.md#usage),
what each stage does is in the [pipeline reference](../reference/diff-check-pipeline.md), and
the findings document's fields are in its
[findings schema](../reference/diff-check-pipeline.md#findings-schema). This guide gives only
the steps.

## Before you start

- Python 3.12+ and uv — check with `uv --version`.
- This repository with the embedding model group installed (first time only, a few GB):
  `uv sync --group models`. A plain `uv sync` removes the group again.
- The `claude` CLI, logged in to your Claude subscription — check with `claude --version`.
  v2, like v1, judges through it (`judge_backend = "cli"`), so no API key is needed. Which repositories
  it may judge: [ADR-0007](../decisions/0007-claude-judges-for-any-target.md).
- A GPU is used when torch sees CUDA; on a CPU the model runs in fp32. Index and check on the
  same kind of machine: one config version gives slightly different vectors on each
  ([backlog](../backlog.md#embedding-dtype-and-device-in-config)).
- A TypeScript repository with a base commit and a head commit (or branch). Only `.ts`,
  `.mts`, `.cts` and `.tsx` files are parsed, less the files `exclude_globs` drops (tests,
  type declarations, generated and vendored code).

## Steps

Run every command from this repository's root.

### 1. Pick a data directory

The data directory holds the indexes and the store for one repository. It can hold several base
commits and config versions side by side. Use a new one per repository, e.g.
`.yotadiff/<repo>-v2`. It is created if missing.

Opening an existing store with a newer yotadiff, even with `yotadiff check`, upgrades its
schema in place, and an older yotadiff then refuses it. The upgrade to schema 4 drops the
index, and the upgrade to schema 5 removes every build holding a statement without a node
count, under every config version, `v1` included; after either, run step 2 again for each
base (it also deletes the old index files), since a check against a removed build fails open. The upgrade cannot be
undone, and re-indexing does not rebuild the suppression list, verdict cache or event log, so
copy a data directory worth keeping before its first run under a newer version. The steps
for an upgrade are in [Upgrading yotadiff](./upgrading-yotadiff.md).

### 2. Index the base commit

```bash
uv run yotadiff index path/to/repo --rev main --data .yotadiff/myrepo-v2 --config config/v2.toml
```

It prints a JSON summary: the resolved commit, how many functions and sub-blocks it
indexed, and seconds per step. The first run under a config version fits and stores the
vector transform; later builds reuse it. A later build into the directory embeds only code
not embedded before; the summary counts both (`vectors_cached`, `vectors_embedded`).

Each base commit you index stays usable until five other commits have been indexed, or indexed
again, since, under the same config version; indexing a commit again replaces its own index.
The index build removes older ones (`builds_pruned`). A check that is using one of them
then fails open. A `prune_error` in the summary, also on stderr, means the
index is good but old ones could not be removed; the next build tries again. Exit code 1 means the build failed; the reason is
on stderr. Exit code 3 means no function at the commit passes the noise filter, so there is
nothing to index, and a check of that base cannot run: it does not even compare the diff's
new functions with each other.

To index a base just before each check of it, add `--if-missing`: when the commit already has
a build under this config version, it returns that
build, `"reused": true` in the summary, and builds and removes nothing, so a check running on
it is not failed. Two such runs on a commit not yet indexed both build, so keep them apart.
After upgrading yotadiff ([Upgrading yotadiff](./upgrading-yotadiff.md)), or on a damaged
index, index without it
([ADR-0013](../decisions/0013-index-if-missing-reuses-a-published-build.md)).

### 3. Check the diff

```bash
uv run yotadiff check path/to/repo --base main --head my-branch \
  --data .yotadiff/myrepo-v2 --config config/v2.toml --out findings.json
```

`--base` must name a commit indexed into this data directory under this config version. The check makes one judge call per
candidate pair at or above `embedding_threshold`, one at a time, so it takes from seconds
to several minutes for a diff of a few functions. Exit code 0
means it finished or failed open; 2 means a bad command line or config.

### 4. Read the findings

```bash
jq '{status, counts, findings: [.findings[] | {verdict, delivery, new: .new_unit.symbol, match: .match_unit.symbol}]}' findings.json
```

`status` is `ok` or `failed_open`. Under v2, as under v1, every finding has `delivery: "log"`: phase 1 is
report-only (`enabled_verdicts = []`), so nothing is meant for the agent yet. A finding's
`verdict`, `proposed_change` and `reasoning` say what the judge found; `new_unit` and
`match_unit` give file, symbol and lines.

## Check uncommitted work in one command

`scripts/review.py` does steps 1–4 for the work in a repository as it stands, committed,
uncommitted and untracked (ignored files are left out). Run it with yotadiff's own Python, so
that uv does not remove the models group:

```bash
cd path/to/repo
path/to/yotadiff/.venv/bin/python path/to/yotadiff/scripts/review.py
```

The base is the merge base of `HEAD` and the main branch (`--main`, default `main`): the local
branch, or `origin`'s in a clone that has no local one. It is indexed with `--if-missing`, so
only its first run builds it; the config is `config/v2.toml` (`--config`). It prints every
finding but `not_similar`, whatever its
`delivery` ([ADR-0010](../decisions/0010-judge-filters-invoking-llm-decides.md)), or `none`, or
`not checked` when no function at the base passes the noise filter (no check runs, so the new
code is not compared even with itself), or the step at which it failed open (after a failure at
`load_index`, a hint to rebuild the base with plain `yotadiff index`), then any warning, such as old builds not pruned. It always exits
0, except 2 for a bad command line. It takes minutes, so run it in the background. A second run on
the same repository waits its turn; if one run holds the turn for over 2400 s (`--wait`), it fails
open at `lock`. A queue of runs that each finish in time never times out.

It changes no ref, index or working file: the snapshot is a commit nothing points at, which git
prunes later. Everything else goes to `~/.local/share/yotadiff/<repo>-<hash>/` (`--home`), one
directory per repository, shared by its worktrees:

- `data/` — the data directory, and `lock`, held while a run indexes and checks;
- `runs/<time>-<snapshot>-<random>/` — `run.json` (the main branch ref used, base, snapshot,
  config version, status `ok`, `not_checked` or `failed_open`, warnings), `snapshot.patch`,
  `findings.json`, and `answers.json`, with a place per finding for the LLM's and the user's
  answer ([below](#record-and-count-the-answers)). A run that failed open, or was not
  checked, may have no `findings.json`.

Runs quote the code they checked, so keep them out of any repository. A failure before the
snapshot (no such main branch, say) saves no run.

### Record and count the answers

`answers.json` lists each finding the run printed, by `finding_id`. Under `llm`, the invoking
LLM writes its `decision` and `evidence`. Under `user` goes only what the user said: a
`decision` and a `note` in their words, and three answers, each `true`, `false` or `null`
(not answered). The [definition of done](../definition-of-done.md#3-it-proves-useful-on-real-work)
owns what they mean; in short:

- `right` — the finding names code that really is a copy or a re-write. Whether it is worth
  changing is the next answer, not this one.
- `led_to_change` — it led to a change the user approved: existing code reused, or a shared
  helper made.
- `planted` — the copy was planted as a test, so the finding counts for nothing.

A run that prints a finding ends with a line asking for these. To count them across a
repository's saved runs:

```bash
cd path/to/repo
path/to/yotadiff/.venv/bin/python path/to/yotadiff/scripts/review.py --tally
```

It checks nothing and saves no run. It counts the runs under the config's version (`--config`,
default `config/v2.toml`), as the
[definition of done](../definition-of-done.md#3-it-proves-useful-on-real-work) asks:

- **runs**, and of them those that failed open, never finished (still running, or killed),
  had no function to check, or cannot be read;
- **sessions**: the branches with a run that finished `ok` and checked at least one function
  (`counts.units_checked` in its `findings.json`; a detached `HEAD` counts by its commit),
  so several runs on one branch are one session. A branch whose runs showed only planted
  findings is a test, and is left out; one that showed no finding counts;
- **findings shown**, each once however many runs showed it, less the planted ones. They are
  read from each run's `findings.json`, which nothing edits, so a finding whose entry in
  `answers.json` was lost still counts, as not yet read;
- of those, the findings **read by a person** (`right` answered), the ones **right**, and
  the ones that **led to an approved change**, which counts only a finding marked right too;
- each finding **not yet read**, with the last run that showed it.

When runs answer one finding differently, the latest answer to each question counts, and a
`null` does not erase an earlier answer. A finding's id changes when either piece of code
does, so a copy edited between two runs counts as two findings, and the older one stays not
yet read until it is answered in its own run.

Each of these is named in a warning: a finding marked as leading to a change but not as
right; an `answers.json` that does not parse, or holds an answer other than `true`, `false`
or `null` (its findings then read as not yet read); and a run whose `run.json` or
`findings.json` cannot be read, which is not counted (a run whose `run.json` does not parse
has no known version, so every version's tally names it). The report holds no code and no
finding's text: beside the counts it names only the runs' directory, finding ids and runs.
Of a private repository's report, copy only the counts into this repository
([ADR-0014](../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)).

Three things it cannot see, to check by hand: whether a session was held up (a failure
before the snapshot saves no run); whether an answer under `user` is the user's own word;
and a test session whose planted copy was missed, which shows no finding and so counts as a
session.

## Check it worked

`findings.json` has `"status": "ok"`, `"failure": null`, and `counts.units_checked` above 0
when the diff touches a function that passes the noise filter. A diff that only touches
tests, generated files or short functions checks nothing and gives no findings, which is
correct. A short function is not indexed either, so a statement repeated across several
short functions is not seen: leave that case to the review
([backlog](../backlog.md#a-statement-repeated-across-small-functions-goes-unseen)).

## Undo it

Delete the data directory (for `scripts/review.py`, its directory under `--home`). Nothing outside it is written, except the snapshot objects
`scripts/review.py` leaves for git to prune, and the model weights in
`~/.cache/huggingface`.

## Troubleshooting

When a check fails open, stderr shows `yotadiff check: failed open at <step>: <error>`, and
`failure` in the document holds the same.

### "the store holds no index; run `yotadiff index` first"

The data directory has no finished index: none was built, its first build stopped part-way, or
a newer yotadiff upgraded the store (step 1). Run step 2.

### "no index of --base … under config 'v2'; run `yotadiff index --rev …` …"

The data directory holds indexes, listed at the end of the message, but none of this commit
under this config version: it was never indexed there, or it has been pruned (step 2). Index
`--base` into it with the same `--config`, or point `--data` at the directory that holds it.

### "index build … is not in the store (pruned?)"

The index was pruned while the check ran, most often because its base was indexed again. Run
the check again; index the base first if it is no longer listed. An index pruned as the check
started gives "cannot load from …" instead.

### "unknown model '…'; known: …"

The config's `embedding_model` is mistyped or not a supported model. Check it against the
[configuration reference](../reference/configuration.md).

### "… is not installed; run `uv sync --group models`"

The models group is missing, most often because a plain `uv sync` removed it. Run
`uv sync --group models`.

### "BudgetExceededError: time budget of 1800 s ran out before judge"

The check ran past `time_budget_s` (1800 s in v1 and v2), almost always in the judge. Re-run with a
smaller diff, or use a config version with a larger budget.

### `claude` CLI errors at the judge step

The CLI is missing, logged out, or over its usage limit. Run `claude` once by hand to log
in, then check again; cached verdicts are reused, so a re-run is cheaper.

## Related docs

- [Architecture](../reference/architecture.md) — the data directory and where code leaves
  the machine
- [Configuration](../reference/configuration.md) — every field, and what each config version sets
- [Changing the configuration](./changing-the-configuration.md) — running under a new
  version
- [Upgrading yotadiff](./upgrading-yotadiff.md) — re-indexing a data directory in use after
  an upgrade
