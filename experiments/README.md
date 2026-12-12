# Experiments

Phase 0's offline measurements (the spec's "Evaluation and rollout"): the pinned target, the
datasets, the runner that scores a config on them, and the append-only log of experiments
E1–E4. This file owns the dataset formats, the scoring and the log format. The code is a
second composition root outside the package
([ADR-0002](../docs/decisions/0002-experiments-as-a-second-composition-root.md)): it reuses
`pipeline.build_index` and `pipeline.check` and the adapters' factories, and does its own git,
network and file I/O. Nothing in `toki` imports it. Run every script from the repository
root.
D-numbers (D1, D19, …) in this file, the scripts and the log entries are the user's phase 0
decisions, listed in the
[phase 0 decision list](../docs/records/2026/2026-11-21-phase-0-prototype-and-benchmark/decisions.md).
How to run an experiment end to end is the
[experiment guide](../docs/guides/running-an-experiment.md).

## Target

hono v4.13.19 @ `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee` (D1), pinned in `target.py`.
The fragment harvest adds typeorm 1.1.3 @ `7a2707cb6a956db1e0c9d43e77ed00a324286f51` and
mikro-orm v7.2.13 @ `0b67de86038ebf519f3fd8521f70d07bdbd5390e`, both MIT, picked in
[its log entry](./logs/2026-12-02-fragment-harvest.md). The Python threshold check adds toki
itself, tag `python-experiment-2026-12-07` @ `4249a2aeedba739f7cfa3b2c7c1bdb7515c94334`
([its entry](./logs/2026-12-07-phase1-python-thresholds.md)). Only a repository pinned in
`target.py` is a public target (ADR-0005); `TARGETS` names them for the scripts that take
`--target`, and `fetch(target)` clones any of them into `.cache/targets/<name>`.

```bash
uv run python -m experiments.target   # shallow-clones it into .cache/targets/hono
```

The clone is made in a temporary directory and renamed into place, so an interrupted clone
leaves nothing behind. It is kept and checked for the pinned commit on every call. `.cache/`
is git-ignored; it also holds the runner's indexes and stores
(`.cache/experiments/<dataset>-v<N>/<config version>-<config hash>/`).

## Datasets

Under `datasets/`, each versioned: a changed rule, seed or input is a new version beside the
old one, never an edit.

**Third-party code.** The seeds and patches under `datasets/` quote source code from four
public projects, each under its own MIT licence and copyright: hono (`hono`, `seeds-v1.json`,
`fragments-v*`, `reimpl-v*`, `partial-v1`), and typeorm, mikro-orm and ionic-framework
(`fragments-real-v1`), at the commits `target.py` pins (`partial-toki-v1` quotes toki's own
code). toki's own `LICENSE` does not cover that code: each project's `LICENSE` at its pinned commit does.

- **`seeds-v<N>.json`** — the functions the re-implementation test re-implements (A9), made
  by `uv run python -m experiments.select_seeds`. It records the target, the script, the
  random seed, the config version whose F4 filter it used (`v0`), the size of the candidate
  pool, tallies by module, size band and kind of logic, and one entry per seed (`id`, `file`,
  `symbol`, `lines`, `module`, `statements`, `band`, `kind`, `exported`). The selection rule
  is in the script's docstring; the same version always gives the same file.
- **`<name>-v<N>/dataset.json`** — a set of test diffs the runner checks:

  ```json
  {"name": "reimpl", "version": 1,
   "target": {"name": "hono", "commit": "676c8f8…"},
   "cases": [{"id": "…", "patch": "patches/….patch",
              "original": {"file": "src/…", "lines": [10, 42]},
              "planted": {"file": "src/…", "lines": [5, 30]}}]}
  ```

  `patch` is a unified diff, relative to `dataset.json`, applied at the target commit.
  `original` is the ground truth: the existing code the patch duplicates. `planted`, when
  known, is where the duplicate sits after the patch. Other keys are ignored by the runner.
- **`partial-v<N>/`** — the synthetic partial-clone set (A10), a test-diff dataset made by
  `uv run python -m experiments.partial_clones`. Each case lifts a loop or `if` sub-block
  (the **donor**, which passes F4 and has a fingerprint no other sub-block shares) and plants
  it, re-indented, right after the first statement of a function in another module (the
  **host**, used once). `original` is the donor's lines, `planted` the lines it takes in the
  host after the patch, so a right flag must come from the modified host and hit the changed
  lines (F1). Extra keys: `donor` (symbol), `host` (its location), `kind` (`for`, `while`,
  `do` or `if`), `statements`. The document records the script, seed, config version and the
  donor and host pool sizes; the selection rule is in the script's docstring. `partial-v1`:
  100 cases from 507 donors and 184 hosts, over 11 modules. With `--target toki` it makes
  **`partial-toki-v<N>/`** from toki's Python code under `configs/v3-toki.toml` (v3 with
  `source_roots = ["src/toki"]`): donors are `for`, `while`, `if` (not `elif`) and `with`
  sub-blocks (a `try` sub-block holds no `except`), and a host's first statement must also
  start its line and end on it, so the planted code takes the body's indent.
  `partial-toki-v1`: 100 cases from 310 donors and 226 hosts; donors 25 each from `adapters`,
  `model`, `stages` and the top-level modules (`""`); kinds `for` 49, `if` 39, `while` 6,
  `with` 6.
- **`fragments-v<N>/`** — copied code that lines up with no unit, or is cut over two, a
  test-diff dataset made by `uv run python -m experiments.fragments`. The script's docstring
  holds the rules of the four `shape`s (`run`, `partial_block`, `inline`, `split`), the
  donors and the hosts. A cell is a shape and a `length` (3, 5, 8, 12): the exact statements
  of a `run` or `partial_block`, the lower bound of an `inline`'s, or of a `split`'s smaller
  part's. A `split` has no host: its two new functions go at the end of `host`'s file, so its
  `host_band` is `new` and its `host_statements` its smaller part's. The other hosts' bands
  are `5-9`, `10-19` and `20+` statements before the plant, taken in turn within a cell.
  Extra keys: `statements` (the fragment's), `sub_blocks` (sub-blocks that pass F4 inside the
  planted lines), `donor` (its function's location) and `donor_statements`, `host`, and for a
  `split` `parts` (`original`, `planted` and `statements` of each). `control` holds its own
  `patch`, `original`, `planted`, `parts`, `statements` and `donor`: another donor of the
  cell, from a third module, planted in the same place. The runner ignores it; a script that
  compares the two must apply both. The document lists `host_bands`, the `hosts` pool and the
  `cells` with their donors and cases (at most `requested`, 20).

  `fragments-v1`: 205 cases (run 49, partial_block 26, inline 60, split 70) from 184 hosts.
  Donors ran out in some cells. Short: run 8 (9 cases), partial_block 5 (6), split 8 (17),
  split 12 (13). Empty: run 12, partial_block 8 and 12, inline 3 (F4 keeps no function under
  5 statements). Known limits:

  - **Undeclared variables.** A plant keeps the donor's names, so it parses but would not
    type-check.
  - **Sub-blocks.** 40 of 60 `inline` and 56 of 70 `split` cases hold a sub-block that passes
    F4, which block search may find alone; only `sub_blocks` = 0 isolates the fragment.
  - **Parts below F4.** All 20 cases of `split` 3 have a part under 5 statements, which is
    never checked; with both parts over F4 and `sub_blocks` 0, 5 splits remain.
  - **Hosts repeat.** A host is used once per cell, not once per dataset: 4 hosts take two
    cases. A `split` uses a file once here.
  - **Controls** match `statements` exactly except in `split`, whose controls are up to 41
    statements smaller or 7 larger (over 2 apart in 10 of 70 cases). A control's sub-blocks
    and lines are not matched.

  `fragments-v2` is made another way, by `uv run python -m experiments.fragment_edits`: edited
  copies of the 60 `fragments-v1` cases of 5+ statements, `sub_blocks` 0 and, for a `split`, both
  parts over F4. Only the planted lines change. Extra keys: `edit` (`rename`, `literal`,
  `insert`, `delete` or `rename_insert`; rules in the script's docstring) and `base` (the v1
  case); `planted`, `statements`, `parts` and a split's `host_statements` are the edited
  copy's, the rest the base's, and the
  control is the base's, unedited. The document's `edits` gives each kind's cases and skips:
  267 cases, `rename` 51 and `rename_insert` 51 (9 bases declare no name), `literal` 47 (13 have
  no literal to change), `insert` 58 (2 would hold a sub-block that passes F4), `delete` 60.
  Known limits:

  - **Synthetic.** The edits are mechanical, not an agent's, and one at a time (two in
    `rename_insert`). An edited copy parses but need not type-check or run.
  - **Under F4.** 33 `delete` cases fall under 5 statements, or have a `split` part that does.
  - **Not independent.** One base gives up to five cases, and a kind lacks the bases it skips.
- **`fragments-inline-v<N>/`** — copied logic a model wrote inline in a new function, a
  test-diff dataset made by `uv run python -m experiments.fragment_inline` (B2 of the copy-judging
  effort). One blind call per donor sees a host file and the donor function, and writes a new
  function for the host whose work includes the donor's, inline among statements of its own.
  The calls go through `llm`, cached as `reimpl-v<N>`'s are. The script's docstring holds the
  rules: donors (5–15 statements, a unique fingerprint; the whole pool is drawn), the host
  (another file of the donor's module), how token alignment finds the copied run (from v2,
  one statement of the new function's own may sit between copied ones), the
  rejection reasons (`no_host`, `no_unit`, `calls_donor`, `mentions_donor`, `short_run`,
  `whole_function`, `error` for a malformed answer, and `review` for a case the review
  dropped, from the `--review` file), and the seeded split into parts. `planted` is the copied run's lines
  in the new function, `original` the donor lines it aligns to, each through the braces that
  close a block opened inside it. Extra keys: `part` (`in_sample`, for drafting a prompt;
  `labels`, hand-labelled before any verdict on it is read; `held_out`), `statements` (the
  run's copied statements), `edited` (its other statements, 0 or 1), `sub_blocks` (only
  `sub_blocks` = 0 isolates the copy from block search), `donor`
  and `donor_statements`, `method` (the donor is a method or constructor), `function` (the new function's location) and `function_statements`,
  `module`, `band`, `kind`, `name`, `purpose` (the model's one sentence, for the check that
  the case makes sense in its host), `similarity` (raw tokens, donor against the new
  function) and `model`. The document gives the `donor_pool`, the donors `drawn`, `rejected`
  (count by reason), `parts` (count by part) and `failed` (each rejected donor, `method`, its
  `reason` and `detail`). No version was frozen: v1 and v2 fell short of their rules (the
  log entries [2026-11-29-fragment-inline-v1](./logs/2026-11-29-fragment-inline-v1.md) and
  [-v2](./logs/2026-11-29-fragment-inline-v2.md); v2's review is in
  `datasets/fragments-inline-v2.review.json`), and the effort that built the generator
  stopped there ([the record](../docs/records/2026/2026-11-29-copy-judging.md)). `--version` picks only the prompt; the rules are
  the current code's, so an earlier version is rebuilt from the script its log entry hashes.
  Known limits:

  - **Selection effect.** The copies are near-verbatim by design: the prompt asks the model to
    keep the donor's statements and their order, and the 5-statement run floor drops what
    drifts further. So retrieval on this set is an upper bound on what an agent's inlined
    copies give, and the set holds no copy under 5 statements.
  - **No nested copies.** v1's prompt let the model wrap the copy in a local function or
    callback, which the run rule cannot see (the parser's flat statements hold the closure as
    one statement); v2 asks for the copy in the function's own body. So the set does not test
    a copy nested in a closure, a kind agents do write.
  - **A small pool.** At the pinned commit 196 functions pass the donor rules, over 7
    modules (`jsx` 55); only 81 hold no sub-block that passes F4.
- **`fragments-real-v<N>/`** — real copied fragments from public code, made with no model
  and no judge by `uv run python -m experiments.fragment_cases --labels
  datasets/fragments-real-v<N>.labels.json` from the [fragment harvest](#fragment-harvest)'s
  candidates (duplications and edited candidates). One folder per target,
  `<target>/dataset.json` with `base.patch` and `patches/`, and a `manifest.json` beside them.
  - **One synthetic base per target**: the pinned commit with every case's copy and control
    removed, as whole lines. `base.patch` holds the removal; `target.commit` is the base
    commit the script makes from it in the target's clone (`commit_patch` on `pinned`, the
    runner's identity and fixed dates, so the hash is the same on every machine), and
    `target.base_tree` its tree. Each case's `patch` re-adds its copy on that base, so one
    index of the base serves every case. A runner must make the base first: run this script,
    or `commit_patch` `base.patch` the same way and check the commit it gets against
    `target.commit` (the removed `fragment_real_search.make_base` did).
  - **A case**: items in an order drawn with `SEED`; per item, the copy's side (`host`, the
    other is `donor`) drawn, and the `patch_shape` taken in turn: `added` (the run re-added
    to its function) or `new` (the whole host function re-added). If that does not fit,
    the other side, then `added` on either side (`fallback`). It fits when the removed lines
    hold nothing but the run (for `added`), keep every earlier case's donor, take nothing
    already removed, and leave the file parsing; else the item is listed under `dropped`
    with its reasons (`donor_removed`, `taken`, `parse`, `shares_lines`, `holds_donor`).
    The base must keep every function no removal touches, unchanged.
  - **A control** per case where one fits, removed from the base too: for `added`, a run of
    the host's length, whole statements on lines of their own, 20 named nodes, with no
    4-statement run equal to one elsewhere, in the host function or else another function of
    the host file; for `new`, the function of the host file nearest in statements that
    passes F4 and has no such equal run. Its `original` is the case's donor, so a pair it
    adds is a cost, not a find.
  - **Split** per target, before any label: items that share a function are one `group`,
    over every harvested item, built or dropped, so no copy sits in both parts; per stratum
    (`edited` for a group of edited candidates only, `inline` when a member is, else `run`)
    two thirds of the groups, drawn with `SEED`, are `held_out`, the rest `development`.
  - **Labels** (`datasets/fragments-real-v<N>.labels.json`): written blind, from the two
    sides' code alone, before any search score or verdict, on one question, worth acting on
    (would a reviewer ask for the copy to be consolidated), with a kind (`copy`, `idiom`,
    `mirror`) and a reason. Then the user's audit (`audit`): every held-out case labelled not
    worth and a seeded 10 of the worth ones; the user's call replaces `worth`, and a flipped
    case takes the audit's kind and reason, the blind label kept as written.
  - **Keys**: `original` (the donor's lines at the base), `planted` (the copy's lines after
    the patch), `part`, `group`, `kind` (`duplication`, `edited`), `harvest` (its id there),
    `shape` (`run`, `inline`), `patch_shape`, `fallback`, `form` (`verbatim`, `renamed`),
    `same_file`, `statements`, `nodes`, `sub_blocks` (host sub-blocks inside the copy that
    pass F4), `host` and `donor` (function, file and lines at the pinned commit), `worth`,
    `label` (the label with `audited` and `flipped`; a flipped one has `by` and `blind`),
    and `control` (`patch`, `original`, `planted`, `kind` `run` or `function`, `lines`) or
    null. The document holds `target`, `script`, `seed`, `config_version`, `harvest`,
    `counts` (with `worth` per part and kind) and `dropped`.
  - **Frozen**: `manifest.json` gives the SHA-256 of every input (the script, the config,
    the labels, the three harvest files) and every output; a rebuild gives the same bytes.
    A changed rule, label or input is a new version. `tests/test_fragment_cases.py` checks
    the outputs, labels and harvest files against it on every run, but not the script or the
    config, which may change without changing the set. `--labels` freezes the whole set: it
    refuses a partial `--targets` and a path outside the repository.

  `fragments-real-v1` (`src/toki/configs/v1.toml`; typeorm, mikro-orm, ionic-framework, as the
  [harvest's entry](./logs/2026-12-02-fragment-harvest.md) picked them): 185 cases from 284
  candidates, 99 dropped; built and labelled in
  [2026-12-02-fragment-real-set](./logs/2026-12-02-fragment-real-set.md).

  | | Held out | Development |
  |---|---|---|
  | Duplications, worth / not | 62 / 44 | 33 / 23 |
  | Edited, worth / not | 5 / 9 | 6 / 3 |
  | Groups | 89 | 43 |

  Patch shape `added` 92, `new` 93; `fallback` 19; controls 129 (64 runs, 65 functions);
  form verbatim 53, renamed 132; shape `inline` 2. The audit flipped 11 of 74 held-out
  labels, all to worth. Known limits:

  - **Copies in three or more places** are under-represented: once one pair of a group is a
    case, another pair that needs a removed side is dropped (`donor_removed`, `taken`).
  - **One labeller and a partial audit.** The development labels and 46 held-out worth
    labels were not audited. 9 of the 11 flips are two groups (4 typeorm where bodies, 5
    ionic backdrop chains), so held-out worth leans on them.
  - **typeorm's excluded trees are still indexed**: a query-builder case may also match a
    copy in `src/driver/**`.
- **`reimpl-v<N>/`** — the blind re-implementation set (A9), a test-diff dataset made by
  `uv run python -m experiments.reimplement --version N` from `seeds-v1.json`. Two separate
  model calls per seed (D6): a **describer** sees the seed's code and writes a behaviour
  description without its names; a **re-implementer** sees only that description and the text of a
  **neighbour** (another file of the seed's module, same extension, preferring files of at
  most 300 lines), never the seed's file, and writes a new function under a name of its own.
  The patch appends that function to the end of the neighbour, with the seed still in place.
  `original` is the seed, `planted` the function unit the parser finds in the appended lines
  under the answer's `name` (or, if none has it, the only outermost one, when it ends on the
  last appended line); a case with neither is listed under `failed`, so a helper never
  stands in for the answer's function.
  Extra keys: `seed` (its id), `module`, `band`, `kind`, `name`, `description`, `models`, and
  `similarity`, the token-sequence ratio between seed and re-implementation (0 to 1; trivial
  functions score high however they were written), which orders the hand check for copying.
  The document lists seeds that gave no case under `failed`, and the `backend` and
  `models` that made it. The two versions differ only in their prompts (`PROMPTS` in the
  script; a version's prompts never change, so its dataset rebuilds from its cache):

  - **`reimpl-v1`**: the description lists the seed's steps in plain words, and the
    re-implementer is told the codebase is hono. Too easy: the steps read as pseudo-code and
    the model knows hono, so 24 of 118 cases score `similarity` ≥ 0.9 and 41 reuse the
    seed's name although no prompt gives it (D17). Kept as the easy tier.
  - **`reimpl-v2`** (the default): the description says what the function does, not how
    (no steps, control flow or constant names), and the re-implementer's system prompt says
    only that the codebase is a TypeScript web framework. Median `similarity` 0.66 (v1:
    0.76); 12 cases at ≥ 0.9 (v1: 24), 49 below 0.6 (v1: 31), 32 reuse the seed's name (v1:
    41). Short, well-known functions still come out near-identical, so read a result by
    `similarity` band too.

  Both made by `claude-sonnet-5-5` through the `cli` backend. v1: 118 cases, 2 failed;
  v2: 117 cases, 3 failed. Each failure is a re-implementation written as an arrow returned
  by an immediately invoked function, which is not a function unit under the parser's rules.

  Known limits of both tiers:

  - **Not fully blind.** The model recalls hono. v2 removes the name only from the
    re-implementer's system prompt: the describer is not told to leave it out, and 51 of
    v2's 117 descriptions say "Hono" (v1: 49 of 118); the neighbour file is hono source too.
    Re-implementations often import names from the seed's own file that neither the
    description nor the neighbour gives, some of them not exported there (the PR #6 review
    counted about 13 v1 and 9 v2 cases by regex), so those patches parse but would not
    type-check, and a re-implementation that delegates to the seed's siblings is thinner
    than a true rewrite. `similarity` does not show this. A tier without these limits is in
    the [backlog](../docs/backlog.md).
  - **Join the tiers on `seed`, not `id`.** Ids number the cases that succeeded, in seed
    order, so a seed that fails in one tier shifts every later id.

  ```bash
  uv run python -m experiments.reimplement [--version 1|2] [--backend cli|api] [--model M] \
      [--limit N] [--jobs J] [--out DIR]
  ```

  `--limit` (a trial run on the first N seeds) needs `--out`, so it never replaces a
  committed dataset; a rerun removes patches the new dataset no longer lists. A failed model
  call (a timeout, a rate limit) writes nothing and exits non-zero; the answers that came are
  cached, so a rerun retries only the failed calls.

  The model calls go through `experiments/llm.py`, the one place in `experiments/` that
  sends code to a model ([ADR-0014](../docs/decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)).
  Its backends: `cli` (the default) runs the `claude` CLI in print mode on the user's
  subscription (D14), through the package's `claude_cli` adapter
  ([ADR-0007](../docs/decisions/0007-claude-judges-for-any-target.md)), blind: an
  empty temporary directory, no tools, settings, MCP servers or saved session, and no `ANTHROPIC_*`, `CLAUDE_CODE_USE_*` or `CLAUDE_API_KEY` variable
  in its environment, so it never bills the API or calls anywhere but Claude. `api` calls
  the Messages API with the key the judge uses (`ANTHROPIC_API_KEY`, else `CLAUDE_API_KEY`)
  and spends API credit. The default model is
  Sonnet 5.5 on both (`sonnet` for the CLI, `claude-sonnet-5-5` for the API); `make_ask`
  also takes an effort, which both backends pass on (the default leaves it unset). Answers are
  cached in `.cache/reimpl-v<N>/<backend>/<model>/`, so a stopped run resumes and a rerun
  makes no call; an answer cached for another neighbour file is refused, and one written from
  another prompt (a changed description, say) is made again, except entries cached before
  their prompt's hash was recorded, which are taken as they are. The cache is git-ignored, so a
  dataset rebuilds byte for byte only on the machine that holds it.

## Runner

```bash
uv run python -m experiments.runner experiments/datasets/<name>-v<N>/dataset.json \
    --config src/toki/configs/v0.toml --out run.json
```

It takes only datasets for a pinned target (its `target.name`, hono if not given, and
`target.commit` must match one in `target.py`), and stops with a message otherwise. It indexes the
target commit once per config (`ensure_index` reuses a stored build only when a check under the
config would take it, `pipeline.reusable_build`), then for each case commits the patch on that commit (git
plumbing in a scratch clone that shares the cache's objects, with the patch's line endings
kept) and runs `pipeline.check`. A patch that does not apply fails its case open (stage
`apply_patch`, a miss, with no judge call), and the run goes on. A real run calls the
judge: with the default `judge_backend = "api"` it needs the API key and spends money; a
config with `judge_backend = "cli"` runs it on the subscription instead.

**Retrieval only.** `--retrieval` calls no judge: `runner.FlagAllJudge` flags every candidate
search hands stage 7 as `reuse_existing`, with both whole units as the matched range (D21).
Its recall, recall@k and MRR measure what search hands the judge, not the embedder's raw
ranking: stage 4 keeps `top_k` candidates per unit and level, suppression drops some, and
stage 8 merges each (new function, match function) group into one finding. A flag ranks by
the best cosine in its merge group (`rank_cosine`), not by its finding's, which is the
widest pair's. Every pair goes to `FlagAllJudge`, cached or not, so a rerun ranks alike.
Under hash proof a proven pair of a hash-only unit has no cosine: it counts toward no group's
best, and a flag whose group has no cosine at all ranks last (`rank_cosine` 0). (Before the
instruction experiment such a pair raised and failed its case open, as `p014` did in the
Python threshold check; `runner.py`'s SHA-256 went from `ab128033…` to
`e46234dbe921b6298aa30a6e9ea7e782462492e47d6abd5896dcd7261f08d28c`, and nothing else in it changed.)
Its precision and coverage mean nothing. Each arm runs at its embedder's own `max_tokens`,
so stage 3 splits long units differently per arm.
It costs nothing but the embedder (E4 compares embedders this way first). It runs under the
config with `-retrieval` added to its `version` and `prompt_version = "flag-all"`
(`runner.retrieval_config`), so its `--data`, store claim and cached verdicts are never a
judged run's. Under hash proof the `prompt_version` stays the config's, as hash proof needs
one that tells the proof; the version alone keeps the run apart.

The index and store live in `--data`. Its default is keyed by the dataset version and by a
hash of the full config, so two arms that differ in any setting never share an index,
transform or verdict cache, even under one `version`. The directory records its config in
`config.json`, and the runner refuses a `--data` made under another config. Adding a field
to `Config` changes every config's mapping, so a directory made before the field existed
(e.g. before `judge_backend`) is refused, and the default `--data` moves to a new hash:
the run rebuilds its index and starts with an empty verdict cache.

**The verdict cache outlives the run.** Stage 5 reuses a stored verdict for the same pair
under the same config, so a rerun into the same `--data` makes few or no judge calls. A
store judged before 2026-12-11, when units' places joined the verdict key, does not answer a
run: stage 5 looks up only the new key, so every pair is judged again, and only the scripts
that replay a logged run read the old rows (`common.stored_verdict` with `placeless`). Such a
rerun does not measure the judge again, and its `judge_calls` counts and per-case `latency_s`
reflect the cache. To measure judge variance, or to compare arms on latency, start each run
with a fresh `--data`.

**Sampling.** `--sample N` runs N of the dataset's cases, drawn with `--seed` (default
`common.SEED`) and spread over the similarity bands (`<0.6`, `0.6-0.9`, `>=0.9`, the cases'
`similarity`; cases without one form one more band) in proportion to the bands' sizes,
largest remainder first. The output then records `sample` (`n`, `of`, `seed`). A judged run
costs about 30 to 40 judge calls per case under v0 (`top_k` 10 at two levels, D19). A
`similarity` that is not a finite number is refused when the dataset loads.

**Experiment configs.** Configs made for one experiment or baseline, rather than shipped,
live in `experiments/configs/`: `v0-cli.toml` is v0 with `judge_backend = "cli"` (the
judge on the subscription) and `time_budget_s` 3600, so no case fails open on judge latency.
`e4-qwen3.toml`, `e4-gte.toml` and `e4-voyage.toml` are the E4 arms (D8, D25): v0-cli with
another `embedding_model` (v0-cli itself is the UniXcoder arm). `e4-voyage` sends the
target's code to Voyage AI, cleared for this public target only (ADR-0005), and needs
`VOYAGE_API_KEY`. `v1-sweep-hono.toml` is v1 with step 1's extra sweep exclude globs and the
`sweep_*` keys spelled out, for step 2's `toki sweep` run on hono
(`logs/2026-11-30-sweep-step2-hono.md`, regenerated from its cache in
`logs/2026-11-30-sweep-step2-hono-cached.md`). `v3-toki.toml` is v3 with
`source_roots = ["src/toki"]`, so toki's own code splits into modules, for the Python
threshold check (`logs/2026-12-07-phase1-python-thresholds.md`).

The output holds the dataset snapshot, the full config, the index load time
(`index_load_s`, paid once per run: each case's check reuses the loaded index, so its
latency leaves the load out), the metrics, the same metrics per similarity band
(`metrics_by_band`, for the bands the cases have), and per case its `similarity` and
`band`, status, `hit`, `rank`, flags, counts and latency; a `--retrieval` run also records
`"judge": "flag-all"`. A flag is the finding as `toki check` writes it (the
[pipeline reference](../docs/reference/diff-check-pipeline.md)) plus `right`,
`match_coverage` and `new_coverage`.

Scoring, over every case (a case that failed open counts as a miss):

- a **flag** is a finding with an actionable verdict, whatever the delivery rule decided
  (phase 0 delivers nothing: `enabled_verdicts` is empty);
- a flag is **right** when its match unit overlaps `original`, and, when the case has
  `planted`, its new unit overlaps that;
- **recall**: the share of cases with at least one right flag;
- **rank**: the place of a case's first right flag among its flags by `rank_cosine`,
  highest first (`null` without one); `rank_cosine` is the finding's embedding cosine, or in
  a `--retrieval` run the best cosine of its merge group; **recall_at_1** and **recall_at_5** are the shares of
  cases ranked within 1 and 5, **mrr** the mean of 1/rank (0 for a miss);
- **precision**: the share of flags that are right (`null` with no flags);
- **localisation**: over right flags, the mean share of `original`'s lines covered by the
  matched ranges' match side (`match_coverage`), and of `planted`'s lines by their new side
  (`new_coverage`).

The decision rules read recall at the precision target, 80% (D10). Each flag keeps its
scores and confidence, so a threshold can be swept from one run's output without rerunning.

## POJ-104

The embedding-only sanity check of the embedding model (D7), for E4. POJ-104 is C/C++, which
the parser does not read, so each program is one unit, embedded whole (a long one split and
averaged as stage 3 does), with no parser, alignment or judge.

```bash
uv run python -m experiments.poj104 [--per-class N] [--config FILE] --out run.json
```

It fetches CodeXGLUE's `programs.tar.gz` (8.7 MB, 104 problems of 500 programs) into
`.cache/poj104/`, checks its pinned SHA-256, and reads the programs from it without
extracting them; treat them as untrusted data. It scores CodeXGLUE's test split (problems
81–104, 12,000 programs), or `--per-class` programs of each drawn with `--seed`. **MAP@R**:
for each program, R is the number of other programs of its problem; AP@R is the mean of
precision at each rank ≤ R that holds one of them (counting misses as 0), by cosine; MAP@R
averages AP@R over all programs. It is reported on the raw vectors (`map_at_r_raw`) and after
the config's `transform` fitted on the same programs (`map_at_r_transformed`). The output
holds the dataset (URL, SHA-256, classes, sample), the embedder, the full config and the
metrics.

## E3 alignment grid

Calibrates stage 6 (τ, `gap_open`, `gap_extend`) offline, without re-running the pipeline
per grid point (D33).

```bash
uv run python -m experiments.align_grid DATASET_JSON... --config BASE \
    --arm NAME=CONFIG [--arm ...] [--wrong-per-case N] [--tau ...] [--gap-open ...] \
    [--gap-extend ...] --out grid.json [--rows rows.json]
uv run python -m experiments.align_bootstrap rows.json ARM:TAU ARM:TAU [--n N] [--seed S]
```

For each dataset it runs `BASE`'s retrieval-only check (reusing the index in `BASE`'s
default retrieval `--data`) and keeps the pairs search hands stage 7: every right pair (the
runner's rule) and the `--wrong-per-case` (default 5) wrong pairs with the highest cosine,
the ones that reach the judge first. A case that fails open stops the run, since its pairs
would be missing. Each arm's config names only the transform applied to the node vectors: the
one stored in that config's default retrieval `--data`, so run `runner --retrieval` under it
first. The shortlist and node vectors are `BASE`'s in every arm, so an arm must match `BASE`
on `embedding_model` and `representation`. Node vectors are of the original code, so `BASE`
must use `representation = "original"` and a model that gives node vectors (not Voyage).
Every input (a `BASE` alignment cannot run on or with alignment on, an arm that does not
match, two arms of one name, a τ or gap penalty `Config` refuses, a dataset's target, two
datasets of one name and version, a missing transform) is checked before the first
shortlist. Node vectors are embedded once; each grid point runs `stages.align.align` once per
case, because unit ids are stable only within one revision. Wrong pairs are wrong only by
the dataset's ground truth: some may be real near-duplicates, which the backlog item on a
precision ground truth covers.

The output holds each config in full (`base`, `arms`), and per dataset its commit, case count
and grid. Per grid point (τ, gap open, gap extend) and arm, on each dataset:

- **locality**: `wrong_span_median`, the median over wrong pairs of the larger share of
  either unit's *statement lines* the matched range covers (0 with no alignment; 1.0 for an
  alignment of every statement, since a range never takes in a signature or closing brace),
  and `wrong_whole_share`, the share of wrong pairs whose range covers ≥ 90% of them;
- **separation**: `auc`, the chance a right pair's alignment score beats a wrong one's
  (ties half); `threshold_r90`, the score that keeps 90% of right pairs, and
  `precision_r90`, the share of pairs at or above it that are right, beside `right_share`,
  the share of right pairs among all kept (the precision of no threshold at all);
- **localisation**: over each case's best-scoring right pair (a tie goes to the wider
  matched range), the line precision of its matched range against `original`
  (`match_line_*`) and, with `planted`, against that (`new_line_*`), over the cases whose
  best pair aligned; and the line recall over every case with a right pair in the
  shortlist (a case search missed is left out), an unaligned one counting 0.
  `best_cases` and `best_aligned` count them;
- the medians of the score and span of right and wrong pairs, and the pair counts.

`--rows` writes each pair's case, label, the statement lines of either unit (the
denominator of its span), and its score and span per arm and τ, under `BASE`'s gaps (so the
grid must include them); E3's own `rows.json` predates the span and the statement lines.
`align_bootstrap` reads it and gives the gap in mean `precision_r90` over the datasets
between two settings, with a 95% interval (the 2.5th and 97.5th percentiles, interpolated)
from resampling each dataset's cases (a case's pairs stay together; a draw with no right
pair is drawn again, so a dataset with none at all is refused).

## E2 comparison

E2 (D38) compares arm (a), alignment off, with arm (b), alignment on, from two judged runs
of the same cases:

```bash
uv run python -m experiments.e2_compare DATASET_JSON A_RUN B_RUN [DATASET_JSON A_RUN B_RUN ...] \
    [--target 0.8] [--out compare.json]
```

Stage 6 does not change which pairs reach the judge, but it changes which judged pairs
become flags, in two ways: the judge is asked differently (with alignment on it supplies no
ranges), and stage 8 works on stage 6's ranges (its range checks, and the F9 merge that keeps
a group's widest pair). The alignment threshold only gates delivery, so the cut is swept
from each run's flags (`alignment_threshold` 0 in arm (b)'s config,
`experiments/configs/e2-aligned.toml`, so every flag carries its score). A flag with no score
fails every cut, as in the delivery rule. It refuses two runs not made on the dataset given
(name, version, commit), of different cases, or of a case the dataset lacks; an A_RUN with
alignment on or a B_RUN with it off; a B_RUN whose `alignment_threshold` is not 0; and
configs that differ in more than `version` and the alignment settings. Per dataset it
reports three views: `a/cosine` (arm (a), cut on the embedding cosine), `b/cosine` (arm (b),
same cut: what the prompt change and stage 8 on stage 6's ranges change together) and
`b/alignment` (arm (b), cut on the alignment score). Per view:

- `uncut`: the run as made (recall, hits, flags, precision, flags with no score);
- `at_target`: the most hits at precision ≥ `--target`, and the lowest cut that gives them;
- `precision_by_hits`: for each number of hits, the best precision of a cut keeping at least
  that many, and its cut, so arms compare at equal recall;
- `localisation`: over right flags (uncut), the mean line recall (the runner's
  `match_coverage` and `new_coverage`) and line precision of the match side's merged ranges
  against `original`, and of the new side's against `planted` where the case has one.
  Stage 6's ranges never take in a signature or closing brace, so its line recall of a
  whole-function `original` stays below 1.

`experiments/e2_verdicts.py` explains the hits arm (b) loses. It lists every pair search
hands the judge in the sampled cases (a retrieval run: the list is the same for both arms),
reads each pair's cached verdict from both arms' stores, and for a case only arm (a) hit,
reads arm (b)'s outcome events to say where the case was lost: at the judge (no right pair
actionable), a range check, or the F9 merge. It writes `verdicts.json` (one row per pair)
and `cases.json` (one entry per case). It needs the embedding model and both arms' data
directories under `.cache/experiments/`.

```bash
uv run python -m experiments.e2_verdicts OUT_DIR [--sample 30] [--seed 20261121]
```

## Phase-1 settings

Two scripts set what E1–E4 leave to S18b (`src/toki/configs/v1.toml`), and a third re-checks those
judged figures on an index built through the vector cache.

`experiments/threshold_sweep.py` lists the pairs search handed the judge in the sampled
cases (as `e2_verdicts`), gives each its cached verdict from the `e1-original-none` judged
store, and, for each cosine cut on a grid, replays stages 7 and 8 on the pairs at or above
the cut (stage 4 drops pairs below `embedding_threshold` before the judge). It reports, per
dataset, the hits, actionable flags and precision at each cut, how many judge calls the cut
leaves, and `keeps_all`, the highest grid cut that keeps every hit. Replaying stage 8 lets a
cut change which pair of an F9 merge group gives the finding. At cut 0 the replay must give
the judged runs' own hits, or the script stops. It needs the embedding model and the judged
data directories under `.cache/experiments/`; it makes no judge calls.

```bash
uv run python -m experiments.threshold_sweep OUT_FILE [--sample 30] [--seed 20261121]
uv run python -m experiments.threshold_sweep OUT_FILE --dataset partial-toki-v1 \
    --config experiments/configs/v3-toki.toml --run JUDGED_RUN_JSON
```

With `--dataset` it sweeps that one dataset, under the config of its judged run, against
that run's hits. A pair hash proof made (ADR-0017) passes every cut, as search keeps it, and
costs a judge call at every cut; each cut also reports `cosine_hits`, the cases hit by a
right flag no proof gave, and `keeps_all` reads those (under a config without hash proof
they are all the hits, so E2's sets read as before).

## Python on toki

The free readings of [the Python threshold check](./logs/2026-12-07-phase1-python-thresholds.md),
by `experiments/python_grammar.py`, no model and no embedder: the **grammar comparison**
(statements per function and per sub-block, and named nodes per run of 4 statements, of toki
under `configs/v3-toki.toml` against hono under v3, each with the share v3's floors cut) and
the **glob check** (for each exclude glob v3 adds to v2, the files of toki it matches, and
those under the source roots). The entry runs the runner and the threshold sweep above on
`partial-toki-v1` with `configs/v3-toki.toml`.

```bash
uv run python -m experiments.python_grammar OUT_FILE
```

[v5's glob check](./logs/2026-12-10-phase1-v5-globs.md), by `experiments/v5_globs.py`, also free:
on toki, pypa/build, redis-py and django at their pinned tags (`target.py`), each glob v4 has
and v5 does not and each v5 has and v4 does not, with the files it matches, and per config the
files under each target's source root that toki parses and the config keeps.

```bash
uv run python -m experiments.v5_globs OUT_FILE
```

`experiments/judge_check.py` compares judge models on a small stratified pair sample. It
lists the pairs search handed the judge in the sampled cases (as `e2_verdicts`), reads each
pair's logged verdict from the `e1-original-none` judged store, and draws `QUOTAS` pairs per
stratum: `missed` (the best right pair of each case where no right pair was called
actionable), `wrong_flagged`, `right_flagged` and `wrong_dismissed`. Each model in
`--models` then judges every pair afresh through the CLI judge, the run's own model included,
so a model difference reads against how far a fresh call moves from the logged one. It
writes `pairs.json` and `summary.json` (per stratum and model, the pairs called actionable;
per model, agreement with the logged verdict and precision on the sample, which compares
models but does not estimate a run's precision). It needs the embedding model and the judged
data directories under `.cache/experiments/`.

```bash
uv run python -m experiments.judge_check OUT_DIR [--models claude-sonnet-5-5,claude-opus-5-5] \
    [--sample 30] [--seed 20261121]
```

`experiments/cached_judged_check.py` asks whether v1's judged findings stay the same on an
index built through the vector cache. Two arms build the pinned base in new data directories
under `e1-original-none`'s retrieval config: `fresh` with an empty cache, `cached` after
building the commit `--back` (100) commits earlier into the same directory, fetched from the
target's URL into the scratch clone. Each arm's pairs on the sampled cases are cut at 0.65, given
their logged verdicts from the `e1-original-none` judged stores (read from a copy, so they are
not migrated; a pair without one is judged once afresh through the CLI judge, for both arms),
and replayed through stages 7 and 8 as `threshold_sweep` does. It stops before any judge call
when more than `--max-calls` (100) pairs need a fresh verdict. The output gives, per set, each
arm's hits, flags and precision beside the 2026-11-23 row at 0.65, the cosine drift between the
arms, and per case both arms' findings, the pairs over the cut in one arm only, and whether
`DRIFT` explains them. The rule is in the log entry's
[Question](./logs/2026-11-29-phase1-cached-judged-check.md#question). It needs the embedding
model, the network and the judged data directories under `.cache/experiments/`.

```bash
uv run python -m experiments.cached_judged_check OUT_FILE [--sample 30] \
    [--seed 20261121] [--back 100] [--max-calls 100]
```

## Judge prompt

`experiments/prompt_check.py` compares judge prompt versions on the same pairs, 3 fresh calls
per pair and prompt through the CLI judge, with `src/toki/configs/v1.toml`'s model and effort. It has
two sets. `held_out_right` and `held_out_wrong` come from partial-v1's cases outside
`--sample`: 20 highest-cosine right pairs whose new unit holds the whole planted block, and 20
wrong pairs at or above cosine 0.65 (one per case, the highest; drawn from the top 40).
`missed` and `wrong_dismissed` are S18b's pairs again (`judge_check.select`), in-sample for a
prompt drafted from their reasonings. Every `claude` process is recorded in `calls.json`
(verdict, confidence, reasoning, matched ranges, and whether they lie in both units, as
stage 7 checks) and counted against a cap of 400; a rerun resumes from it and a reported
usage limit stops it. `run.json` records what the run judges (the config, and the sample and
seed or the set's SHA-256), and a rerun into the same `OUT_DIR` that differs from it stops,
since calls resume by pair id and ids repeat across sets; an `OUT_DIR` with calls and no
`run.json` stops too. Parts, cap and prompts may change between runs into one `OUT_DIR`.
`summary.json` gives each stratum's counts by calls and by majority of
3, the pairs whose calls disagree, and whether the second prompt passes D3's rule on the
held-out set. With two prompts it also gives their `agreement`, on actionable or not and on
the verdict: how often each prompt's repeated calls on a pair agree (`within`, the noise
between fresh calls), how often a call of one agrees with a call of the other (`cross`), the
mean `within` less `cross` (`gap`), and the pairs each prompt answers unanimously, but
differently (`unanimous_flips`). It needs the embedding model and the judged data directories
under `.cache/experiments/`; they are named by the full config's hash, so a field added to
`Config` since those runs leaves them behind (the `--set` form below needs neither).

```bash
uv run python -m experiments.prompt_check OUT_DIR [--prompts p1,p2] [--sample 30] \
    [--seed 20261121]
```

With `--set FILE` it judges a labelled sweep pair set instead, only the parts `--parts` names
(default both), each pair in the stratum `<part>_<kind>`; `summary.json` adds the same counts
per stratum and form (`by_form`: verbatim or renamed copies) and the set's SHA-256.
`experiments/prompt_set.py` builds the set from `sweep_judge.py` runs' hand reads
(`labels.json`, `keys.json`, `calls.json`), and from a further hand read made the same way
(`--hand`). Kinds: `right`, a copies-layer pair labelled worth acting on; `wrong`, a pair of
any layer labelled not worth it; `near`, a near-copies pair worth it. A pair whose two units
are members of one `intentional` copy group of the `--intentional` sweep report has had its
reasoning read, so it goes to `development`; of the rest, `held_out` takes every `right` pair
(at most 20) and 10 `wrong` ones by the seeded round robin over layers, and `development` 3
more `wrong` and 3 `near` ones. The set holds both units' code, from the build the runs judged
(`--data`), and each pair's `delivered` flag from its run (`p1` called it actionable).
`prompt_set` prints how many held-out `right` pairs the runs already delivered (a hand read
has no run, so it counts as unknown): when that is all of them, a new prompt cannot deliver more on the majority reading, so check it before
spending calls. A next attempt leaves out `--intentional`, which sends the copies `p1`
called `intentional` to development (the 2026-12-02 run's ceiling).
A private target's set and outputs stay outside this repository and the target:
both scripts need `--repo` and refuse a path inside either, and `prompt_check.py`, which
sends the code to the judge, also needs ADR-0014 accepted (`sweep.private_root` and
`private_out`, shared with `sweep.py` and `sweep_judge.py`). The judge is the package's
`ClaudeCliJudge`, cleared under ADR-0007 for a repository the coding agent works on.

```bash
uv run python -m experiments.prompt_set CANDIDATES OUT --runs DIR [--runs DIR ...] \
    --data DIR [--intentional REPORT] [--hand FILE] [--repo PATH] [--seed 20261121]
uv run python -m experiments.prompt_check OUT_DIR --set FILE [--prompts p1,p3] \
    [--parts held_out] [--repo PATH]
```

## Fragment retrieval

Measures what stage 4 finds of `fragments-v1`'s copies (is a windowed unit or pre-search
alignment worth comparing?), without the judge.

```bash
uv run python -m experiments.fragment_retrieval [--dataset DATASET_JSON] \
    [--config FILE] [--out FILE]
```

It needs the embedding model on a GPU. Each case's patch, and its control's, goes through
stages 1–4 once, with `embedding_threshold` 0 and `top_k` `WIDE_K` (50). The config's own cuts
are applied offline to those candidates, and the script stops unless that gives the pairs of a
real search at the config on the same vectors. The one difference it allows is a tie: pairs
swapped for as many of the same cosine, at the `top_k` boundary of one unit's list, which the
index may break either way. (The 2026-11-24 baseline passed a check without that allowance, so
its result stands.) The index and store are a
`--retrieval` run's default `--data` (see [Runner](#runner)).

- A right pair is `runner.is_right`: the match unit overlaps `original` and the new unit
  overlaps `planted`.
- A case is **found** when a right pair is at or above the cut and within `top_k`. It is
  **excluded** when its control run is: a pair of a new unit over the control's planted region
  and a match unit over the case's own `original`. **Survival** is found / cases not excluded,
  with a 95% Wilson interval.
- A found case's **kind** is its widest surviving pair: `function` or `block`, or
  `function inside` or `block inside` when every surviving pair's new unit lies inside the
  plant.
- A **miss** is `dropped by F4` (no checked unit over the plant, or no indexed one over
  `original`), `outside top 50`, `below cut`, or `outside top 10` (a right pair over the cut,
  ranked outside `top_k`).
- **Gate 1**, the rule: stop when every host band with `MIN_BAND` (10) cases not excluded has
  `PASS_SHARE` (0.9) of them found, the point estimate deciding. `gate` in the output gives it
  for reading `i` (every case of 5+ `statements`), `ii` (only those with `sub_blocks` 0 and,
  for a split, both parts checked) and `i_by_length`; `new` is the splits' band.

The output holds the dataset, the full config, `wide_k`, `cases` (each with its right pairs'
cosine, rank, level and `inside`, for the patch and the control, and `plant_pairs` and
`control_pairs`, the pairs it hands the judge) and `summary`: survival by shape, length, host
band, split part and cut (0.5 to 0.7), the length-3 cases apart, the gate readings and the
median pairs per patch.

## Fragment options

Compares ways to find the fragments stage 4 loses (Gate 2), without the judge.

```bash
uv run python -m experiments.fragment_options [--config FILE] [--out FILE]
```

It needs the embedding model on a GPU, and runs `fragments-v1` (each patch and its control)
and, for the cost, every case of `reimpl-v1`, `reimpl-v2` and `partial-v1`, through
[Fragment retrieval](#fragment-retrieval)'s harness. The arms, their settings, the survival
and cost measures and the rule are in the log entry's
[Question](./logs/2026-11-24-fragment-options.md#question).

The output holds the datasets, the full config, the settings, `index_size` (units and
windows), `functions` (the names a cost pair's numbers index), `cases` (each arm's right pairs
for the patch and the control), `costs` (each patch's merged pairs, v1's and every arm's) and
`summary`: v1's survival, each arm's at every cut of its grid (alone, and with v1's pairs) with
the pairs it adds (median and p90, pooled and by set), its `operating_cut`, and the `gate`. `ties` counts and
names the patches where the offline check allowed a tie. With `--out`, the raw rows are kept in
`<name>.partial.json` as each dataset completes, until the output is written.

## Fragment edit options

Compares the fragment options again on edited copies, at cuts fixed beforehand, without the judge.

```bash
uv run python -m experiments.fragment_edit_options [--out FILE]
```

It needs the embedding model on a GPU, and runs every `fragments-v2` case and its control
through [Fragment options](#fragment-options)' arms d, a, b and c50. The cost is not measured:
the script recomputes each arm's mean added pairs from that entry's logged output and stops
unless the fixed cut is the lowest within 0.5. Every case is scored, whatever its size. The
rule is in the log entry's [Question](./logs/2026-11-24-fragment-edits.md#question).

The output holds the config, `cuts`, `cost`, `cases` (each arm's right pairs) and `summary`: per
edit kind (`kinds`) v1's survival and each arm's at its cut and the grid cuts beside it, in union
with v1 and alone; their `means` over kinds; `verbatim` (the logged rows of the same bases, per
kind's bases and `all`); the `outcome` and the `best` arm.

## Fragment built check

Removed with statement windows (ADR-0016). The code it ran is in git history at commit
`1a4e57b` (`git show 1a4e57b:experiments/fragment_built_check.py`). The log entries that
ran it, and their run outputs, stay: the
[2026-11-25 built check](./logs/2026-11-25-fragment-built-check.md), its
[2026-11-29 rerun](./logs/2026-11-29-fragment-built-check-rerun.md) on the vector cache, and
the [2026-12-02 window pair cap](./logs/2026-12-02-window-pair-cap.md).

## Fragment judged

Removed with statement windows (ADR-0016). The code it ran is in git history at commit
`1a4e57b` (`git show 1a4e57b:experiments/fragment_judged.py`). Its log entry
([2026-11-25](./logs/2026-11-25-fragment-judged.md)) and run outputs stay.
Its `is_limit` moved into `sweep_judge.py`.

## Hash match

Measures what an equal normalised hash finds of copied code, and what it costs, with no
embedding and no judge: `uv run python -m experiments.hash_match [--config FILE] [--out FILE]`.
It hashes hono's units and statement runs of 2 to 8 (stage 2's fingerprint), then those of each
patch of `partial-v1`, `fragments-v1` (and its controls) and `fragments-v2` that overlap the
changed lines, and pairs equal hashes at node-count floors (`StatementNode.nodes`). The arms
and the rule are in the log entry's [Question](./logs/2026-11-29-fragment-hash-match.md#question).
The output holds `index_size` per arm, `summary` (per set, arm and floor: recall over eligible
and all cases, other pairs, control hits, `fragments-v2` by edit kind; the pooled other pairs;
the arms that pass rules 1–3), `collisions` (hono's equal-hash pairs between functions per arm
and floor, with a sample of 20 to label) and `cases` (each patch's pairs as arm, size, right).
Its runs come from `experiments/statement_runs.py` (see [Fragment harvest](#fragment-harvest)).

## Hash proof

Hash match v2, for the hash-proof plan: what an equal normalised hash of whole units, or of
statement runs within units, reaches of `fragments-real-v1`'s copies, and what its pairs cost
in judge calls. No embedding and no judge:
`uv run python -m experiments.hash_proof --out DIR [--targets NAME ...] [--config FILE]`.

Per target it hashes every unit at the base (stage 2's fingerprint, F4's statement floors
lifted, `exclude_globs` kept) and every run of 4 statements cut from a function or a
sub-block (`statement_runs` with `any_level`; a sub-block's run that is also its function's
is kept once). `typeorm`, `mikro-orm` and `ionic-framework` are read at their synthetic base
(`floor_search.make_base`, after the set's manifest check) with every case's plant and
control patch; `hono` at its pin with [Hash match](#hash-match)'s three sets, for comparison.
A patch's spans over its changed lines are looked up at floors of 20, 30 and 40 named nodes
on both sides; a unit pairs only at its own level, and a match whose unit or function the
diff replaces is left out and counted (`excluded`). The pairs the judge would get are one
index function per diff function and bucket (an equal hash), the same module first, then the
most shared directories; then one pair per diff function and index function. The arms, the
counting and the rule are in the log entry's
[Question](./logs/2026-12-03-fragment-hash-proof-yield.md#question).

`DIR/<target>.json` holds the target, the base, the full config, `index_size` per arm, `own`
(each indexed function read as if newly added, and the spread of bucket sizes, per arm and
floor), `left_out` (what `named_nodes` does not count) and `cases` (per plant and control
patch, arm and floor: `reached`, `pairs`, `excluded`, `capped` under total caps of 3, 5 and
10, and `list`, every pair with its locations, nodes, form, mirror mark, right mark and bucket
size). A target whose file exists is not run again. Once all four are in,
`DIR/summary.json` holds the cost per target, arm and floor, the reach on each cost target,
the worth copies among the F4 drops by donor, and `rule`.

**The judge test** (`experiments/hash_proof_judge.py`): `p1` against `p1` told what the hash
proved, paired, on the copies a run hash proves:
`uv run python -m experiments.hash_proof_judge --out DIR [--judge --part PART [--limit N]
[--calls N] | --summary --part PART]`. Every run first collects, with no model: each
`duplication` case's plant patch looked up by the run arm above at 20 named nodes, and for
each case with a right hit, the two functions the best one sits in and its proof (the lines
the aligned right hits cover, `verbatim` or `renamed`, and the tokens that differ), checked
against the yield run's `reached`. `DIR/items.json` holds them, with the slice marks (F4
drop, whole-unit reach at 20, run reach at 30), and a later run must collect the same. Every
arm is one `experiments/llm.py` call with `p1`'s system text and config v1's model and effort;
the told arms add a proof line before the units and ask no ranges, and `told_strict` rules
out `not_similar` on a verbatim proof. `--judge` asks each pair and arm `--calls` times,
resumable from `DIR/calls-PART.json` through `sweep_judge`'s call loop (`Calls`,
`run_layer`); `--summary` writes the paired comparison, its slices and the rule to
`DIR/summary-PART.json`. The templates, the counting and the rule are in the log entry's
[Question](./logs/2026-12-03-judge-prompt-hash-proof.md#question).

## Fragment harvest

Finds real copied fragments in one public target, with no model and no judge:
`uv run python -m experiments.fragment_harvest --target NAME [--config FILE] [--out FILE]
[--counts]`. The functions are those under a `source_roots` entry at any depth (`under_root`),
outside the config's `exclude_globs` and the target's own `EXCLUDE` globs (a mirrored or
generated tree), with their statements as the parser flattens them (`Unit.statements`).

- **Duplication**: an equal normalised run (stage 2's fingerprint) of at least 4 statements in
  two different functions, with at least 20 named nodes. Equal 4-runs at consecutive starts
  on both sides merge into one run, cut back from its end until the whole run is equal, then
  trimmed to its longest part that is whole statements on both sides (brackets balanced, not
  ending on a compound statement's header), since the parser flattens a compound statement
  into its header and its body's statements; in one function pair, a run that overlaps a
  longer one on either side is dropped. A run that
  is the whole body of a function passing F4 is *whole* on that side: whole on both sides it
  is dropped (v1 compares the units), whole on one it has shape `inline`, on neither `run`.
  `form` is `verbatim` when the non-blank lines match ignoring indentation, else `renamed`.
- **Edited candidate**: two equal runs of at least 2 statements in one function pair, in
  order on both sides, with at most 2 unequal statements between them on either side (at
  least one in all) and 20 named nodes together, overlapping no duplication of that pair;
  each part trimmed as above and the whole span whole statements; merged and shaped as above.
- **Cap and groups**: at most 2 duplications (and 2 edited candidates) per file pair, drawn
  with `SEED`; those that share a function are one `group`, numbered from 0.

Copies inside a callback are not harvested: a callback that is not a unit is one statement.
Nor is a run whose last statement ends a block (the last statement of an `if`, loop or `try`
body): the block's closing brace lies after that statement, outside the run's span, so its
brackets do not balance and the run is trimmed back past the block, or dropped when what is
left is under 4 statements. `fragments-real-v1` is harvested under this rule.

Runs are cut by `experiments/statement_runs.py` (`statement_runs`, `prepare_runs`: stage 2
with no statement floor), the product's statement windows at stride 1 until ADR-0016
removed them. Since that move this script, and `hash_match.py`, no longer match the SHA-256
their log entries record: each changed only its imports and the calls that cut and prepare
runs. The harvest still rebuilds its three files byte for byte, and `fragment_cases.py`,
then unchanged, rebuilt `fragments-real-v1` to its manifest's hashes. Since then
`fragment_cases.py` splits target files on newlines only, as git and the parser count lines
(it used `str.splitlines`, which also splits on form feed, U+2028 and others), and its
`--labels` checks its arguments first; it has not been rebuilt since, and none of those
characters is in the set's patches.

The output holds `target`, `rules`, `exclude`, `counts` (`functions`, `runs` and
`not_whole_statements` (equal runs, and those with no whole-statement part), `found`, `whole_both`,
`before_cap`, `duplications`, `groups`, `shape`, `form`, `same_file`, `edited_before_cap`,
`edited`, `edited_groups`), `dir_pairs` (the 10 directory pairs with the most duplications
before the cap; a mirrored tree shows here) and, without `--counts`, `duplications` and
`edited`, each with `id`, `group`, `shape`, `form`, `same_file`, `statements`, `nodes`, and
its sides `a` and `b` (`file`, `function`, `function_lines`, `lines`, `statements` as start
and end indices, `whole`, `code`).

## Fragment real search

Removed with statement windows (ADR-0016). The code it ran is in git history at commit
`1a4e57b` (`git show 1a4e57b:experiments/fragment_real_search.py`). Its log entry
([2026-12-02](./logs/2026-12-02-fragment-real-search.md)) and run outputs stay.
That entry's "D6" names its own effort's rule, not phase 0's D6.

The harness builds the Hugging Face adapter itself, so it hands it the config's
`embedding_instruction`: before the [v4 cut entry](./logs/2026-12-08-phase1-v4-cut.md), a
config that carried one would have been embedded without it. Nothing else changed; its
SHA-256 went from `3f223175…` to
`08059fc918421f052b07ceb337f7d4accfcdcebbf0348bc82a8b4b81d7de4e24`. No logged run used a
config with an instruction.

## Floor search

Measures what F4's statement floor costs and finds on `fragments-real-v1`: v1 search alone
(no windows, no judge) at `min_statements` 5 (`floor5`, the baseline) and 4 (`floor4`),
`min_block_statements` 3 in both.

```bash
uv run python -m experiments.floor_search --arm ARM --out DIR \
    [--targets NAME ...] [--config FILE]
```

It needs the embedding model on a GPU. An arm's config is `--config` (v1 by default) as
`runner.retrieval_config` makes it, with the arm's floor and the version
`<version>-retrieval-<arm>`, so each arm builds its own index in its own data dir. Per
target, it checks the set's manifest (all but the builder and its config, as
`tests/test_fragment_cases.py` does), makes the synthetic base (checked against
`target.commit`) and indexes it, then runs every case's patch and its control's through
stages 1–4 with `fragment_retrieval`'s harness. Found, excluded, survival and the miss
reasons are [Fragment retrieval](#fragment-retrieval)'s, each arm excluding by its own
controls; `outside top 10` is a right pair crowded out of the top 10.

- **Diff side**: the controls barely put a short function on the diff side, so each indexed
  function under 5 statements (`new`), and a sample as large, drawn with `SEED`, of those
  of 5 or more (`sample`), is searched as a diff that touches it would search it: with its
  indexed sub-blocks, their own ids excluded. `pairs` is the number of other functions its
  pairs reach. The `floor5` arm has no `new` function, so its list is empty.
- **Function pairs**: what a patch hands on, a block's pair counted as its functions' pair.
  Against `floor5`, a patch's added pairs are those `floor4` hands on and `floor5` does not,
  and its dropped pairs the reverse.

`DIR/<arm>/<target>.json` holds the target, the arm, the full config, `index` (`functions`,
`blocks`, `reused`, and `seconds`, the build's time, near 0 when a build was reused),
`ties`, `cases` (each with `plant` and `control`: `found`, `pairs`, `miss`) and
`diff_side`. A target whose file exists is not run again. Once both arms' files are in,
`DIR/summary.json` holds each arm's index and survival (`rule`, `no_exclusion`, by target,
by part and worth, by form) and, for `floor4` overall and by target: `drops` (the
baseline's `dropped by F4` cases), `drops_kept` (those `floor4`'s own controls do not
exclude), `drops_found`, `recovered`, `lost` (with `floor4`'s miss reason), the added and
dropped pairs per control and per plant patch, the diff side's means, and `stops`, the
three readings of the rule the log entry states: recovery under `RECOVERY` (0.8) of
`drops_kept` or more than `LOST` (1) case lost; a repository's mean added pairs per control
patch over `COST` (1.0); a repository's `new` mean over its `sample` mean plus `DIFF_COST`
(1.0).

It builds the Hugging Face adapter itself too, and hands it the config's
`embedding_instruction` since the [v4 cut entry](./logs/2026-12-08-phase1-v4-cut.md), as
[Fragment retrieval](#fragment-retrieval) does; nothing else changed. Its SHA-256 went from
`3b3a99c6…` to `33ccea9657831143e60248be12f55a9dcb3c6647f7cba02758ff4d9e8007dea4`.

## Floor judged

Judges what the floor search's `floor4` arm adds to `floor5`'s pairs, under config v1's judge
settings (`judge_model`, `judge_effort`, `prompt_version`), `CALLS` (3) calls a pair:

```bash
uv run python -m experiments.floor_judged --out DIR \
    [--judge | --sheet FILE | --summary]
```

Every run but `--summary` first collects on the GPU, from `floor4`'s index of each synthetic
base ([Floor search](#floor-search)'s `open_target`): every `duplication` case's plant and
control patch through stages 1–4, and every function under 5 statements searched as its
diff side does. Each must hand on the function pairs the floor search's run of 2026-12-03
logged, or the run stops; a patch's added pairs are those its `floor5` run did not hand on.
One unit pair stands for each added function pair: the case's right pair with the best cosine
when the function pair holds one, else its best pair. `DIR/items.json` holds the items
(`group` `patch` or `diff`, `unit` the patch or function harm is counted over, `worth` the
set's label of a right pair on a plant patch, else null), and a later run must collect the
same. The sample (`DIR/sample.json`, drawn with `SEED`): (a) the right pairs of the cases
`floor4` newly finds that are labelled worth; (b) `PATCHES` patches drawn from every held-out
`duplication` patch, with added pairs or not; (c) `FUNCTIONS` newly admitted functions per
repository. Without a flag it prints the counts and the planned calls.

- `--judge`: asks the judge through `prompt_check._ask`, resumable from `DIR/calls.json`
  (an attempt is written before it starts; at most `CAP` (900) attempts, `TRIES` (3) per
  call); it stops on a usage limit, so a rerun goes on. It prints counts, never a verdict.
- `--sheet FILE`: the blind labelling sheet. Every judged pair with no set label that the
  harm reading calls actionable, among as many of the others (at least `DECOYS`, 20),
  shuffled; `FILE` shows the two units' code and nothing else, and `DIR/sheet.json` its
  order. Labels go in `DIR/labels.json` (`labels`: id to `worth`, `kind`, `reason`).
- `--summary`: `DIR/summary.json`. A pair is actionable by majority of its answers; for harm a
  call with no answer counts as actionable, and such a pair needs a label. (a): cases with an
  actionable right pair, of the sample's, against `MIN_FOUND` (0.5); (b) and (c): the share of
  the sample's patches or functions with a pair judged actionable and labelled not worth,
  against `MAX_HARM` (0.05), overall and by target; Wilson intervals; high-confidence counts.

## Floor sweep

What a config's statement floor does to `toki sweep` on hono, with no model judging:

```bash
uv run python -m experiments.floor_sweep --config FILE --data DIR \
    [--repo PATH] [--rev REV] [--out FILE]
```

It indexes `--rev` into `--data` unless a build there serves it (as `toki index` does
without `--rebuild`; the GPU when it embeds), then runs `pipeline.sweep` twice on fresh copies of
`--data` with `runner.FlagAllJudge`, which calls no model: within the config's
`sweep_judge_budget` (`budget`) and with no budget (`unbounded`, every call an empty verdict
cache needs). Verdicts already in `--data` are not calls, so give it a directory nothing
but indexing has written to. The defaults are sweep step 2's clone,
`.cache/targets/hono-sweep-step2`, and its commit `92f4a6f5` (hono plus the deliberate-copies
file;
[2026-11-30](./logs/2026-11-30-sweep-step2-hono.md)). The output holds `rev`, `config`,
`index` (`build`, `functions`, `blocks`, `reused`), and per run the report's `in_scope`,
`built`, `queue`, `judged_groups`, `skipped_groups`, `calls`, `left_out` and `deliberate`,
with `queued_by_layer` (groups per layer and level) and `queued_pairs`.

With any `--repo` other than the default, which may be private, `--data` and `--out` must lie
outside this repository and the target (ADR-0014, decision 4), as `sweep.py`'s private runs
do. That guard came after the logged run, so the script no longer matches the SHA-256
[the floor search](./logs/2026-12-03-phase1-floor-search.md) records; the bytes that ran are
at commit `5c9f4d0`.

## Sweep

Step 1 of the full-repo sweep (`docs/backlog/sweep-design.md`): every copy, near-copy and
file container of a whole build, judged to a budget. The layers, the budget and the rule are
in the log entry's [Question](./logs/2026-11-29-sweep-step1.md#question). Three scripts:

- `sweep_prompt.py` holds the container prompt `c1` (system text, request, six verdicts, two of
  them worth acting on, JSON schema) and `prompt_sha256()`, which the entry's Arms records. A
  changed prompt is a new version.
- `sweep.py` measures, with no judge:

  ```bash
  uv run python -m experiments.sweep [--out FILE]
  uv run python -m experiments.sweep --repo PATH --commit REV [--out FILE]
  ```

  It opens hono's build at the pinned commit (indexing it first into its own data dir,
  `.cache/experiments/sweep-hono-v1/…`, which needs the embedding model on a GPU), or a local
  repository's at `--commit`. The scope roots are the config's `source_roots`, or each
  `--root DIR` given (repeatable); a root matches a directory at any depth, so `src` covers
  `src/…` and `packages/x/src/…`, and the roots used are written as `roots`. The candidates
  JSON holds `layers` (`copies`, `near_copies`,
  `grey_band`, `containers` with the chance baseline and each fact arm's `drop` flags,
  `inside_containers`), each queued in judging order, and `section1` (the design's section 1
  counts again).
- `sweep_judge.py` judges them:

  ```bash
  uv run python -m experiments.sweep_judge CANDIDATES [--judge OUT_DIR]
  ```

  Without `--judge` it prints the queue and planned calls per layer and calls nothing. With
  it, unit pairs go to `p1` through the CLI judge and containers to `c1` through
  `llm.make_ask("cli")`, each layer to its own budget; `OUT_DIR` gets `run.json`,
  `calls.json` (every attempt; a rerun resumes from it and the run stops on a usage limit),
  `judged.json` (per layer: calls, queue, `reached`, items, delivered groups, block
  findings), a blind `sheet-<layer>.json` per layer for the hand reads and `keys.json`.

A local repository counts as private (ADR-0014): both scripts keep its data and outputs
under `~/.local/share/toki/<repo>-<hash>/experiments/` and refuse any path inside this
repository or the target; `sweep_judge.py` needs `--repo` and an accepted ADR-0014.

`sweep_judge.py` took `is_limit` from `fragment_judged.py`, removed with statement windows
(ADR-0016); the function moved into `sweep_judge.py` unchanged, and
nothing else changed. Its SHA-256 went from `39df67a4…` to
`e01777c53602bf0a4462cd572b04a4d2d46d5133cb777f6439278529ce431728`. (The sweep step 1 entries
record `b4a8053b…`, an earlier version; git history holds each.)

## Embedding instruction

`experiments/instruction_check.py` runs [the instruction experiment](./logs/2026-12-07-e4-embedding-instruction.md):
v3's embedding (`plain`) against the same model with a task instruction in front of every
text it embeds (`instructed`), retrieval only, no judge. The instruction comes from
`experiments/instructed_embedder.py`, an `Embedder` that wraps the configured one and is
passed to the runner's `embedder` seam: it keeps the model's `name`, adds the hash of the
instruction in its format to `identity` (so the vector cache and the build key keep the arms apart), counts tokens
with the instruction in place, and offers no `embed_nodes`. Each arm's config is the target's
base (v3 for hono, `configs/v3-toki.toml` for toki) with `version` `<base>-e4-<arm>` and
`embedding_threshold` 0.0, made in code (`arm_config`); the output's `config` block holds the
whole of it.

The shipped config `v4` adopted the instruction: the product's adapter now feeds it from
`Config.embedding_instruction` (the [v4 cut](#v4-cut) checked that its vectors reproduce this
wrapper's). `instructed_embedder.py` is kept as the frozen code of this entry, which cites its
hash, so its docstring's "toki's adapter feeds no instruction" is true of the code it was
measured against, not of toki now.

- `capture` writes one arm's pairs on every case of a dataset, each as `[cosine, proven,
  right]` (the cosine unrounded, `null` for a proven pair of a hash-only unit), and the config
  that ran (the retrieval one); `score` derives each case's hits from them.
- `private` rebuilds a private repository's index under one arm and writes, under its private
  home only (ADR-0014, decision 4), counts: the pairs the sweep's rule would judge at every
  cut of a 0.01 grid, and the AUC of the 30 Nov sweep's hand labels per layer. A labelled
  unit the rebuild lacks is embedded from the old store's code, opened read-only. A labelled
  group of three units or more has no one cosine: it is left out and counted. The labels are
  read before the rebuild, so a missing file shows at once.
- `score` takes both arms' captures of the rule's four datasets (each named `<name>-v<version>`
  from its `dataset.json`; it refuses a file that is not a capture, a capture whose
  instruction or embedder identity is not its arm's, two captures of one arm and dataset, and
  two arms' captures of one dataset with different `dataset` blocks), sets each arm's
  cut (the highest grid cut that keeps every cosine-route hit) and names the case that sets
  it, and applies the entry's rule; it also
  reports the cut that keeps 95% of them, recall@1 in the `<0.6` band and the AUC of right
  pairs against the rest. Given `private` outputs and `--repo`, it reads them at each arm's
  cut into a separate file under the private home (`--private-out`, refused inside this
  repository); it needs one output per arm, of one commit, and writes nothing when they are
  not. The score itself holds nothing from a private repository.

```bash
uv run python -m experiments.instruction_check capture DATASET --arm plain|instructed [--out FILE]
uv run python -m experiments.instruction_check private --repo PATH --commit REV --arm ARM \
    [--data DIR] [--out FILE]
uv run python -m experiments.instruction_check score CAPTURE... [--out FILE] \
    [--private FILE... --repo PATH [--private-out FILE]]
```

## v4 cut

`experiments/v4_cut.py` runs [the v4 cut entry](./logs/2026-12-08-phase1-v4-cut.md): the
cosine cut of the config that adopts the instruction, chosen by a rule written before the
run. Unlike `instruction_check.py`, which wraps the configured embedder in
`instructed_embedder.py`, it takes the instruction from the config
(`embedding_instruction`), through `pipeline.make_embedder`: the product's own adapter. Its
candidate configs are `configs/v3-instructed.toml` (hono) and
`configs/v3-toki-instructed.toml` (toki): v3 and v3-toki with the instruction and their own
versions. A capture runs one at `embedding_threshold` 0.0 with `version`
`<candidate>-capture` (`capture_config`), so it has its own data folder.

- `capture` writes the candidate's pairs on every case of a dataset, as
  `instruction_check.capture` writes them (`[cosine, proven, right]`).
- `score` takes the captures of the four rule datasets and first checks each against the
  instruction experiment's instructed capture of the same dataset: the same embedder
  identity, dataset snapshot and cases, the same cases hit by each route, and per case the
  same count of pairs, proven pairs, right pairs and pairs with no cosine, with cosines
  (matched in sorted order, as pairs carry no unit ids) within `DRIFT` (0.007). If one does
  not reproduce, it writes the reasons, no cut, and exits non-zero. Else it applies the
  rule's cut and counts the pairs left per dataset against v3 at 0.65 (the experiment's
  `plain` captures).
- `confirm` reads the score and `threshold_sweep`'s replay of the judged reimpl-v2 run, and
  steps the cut down by 0.05 while the replay at it has fewer cosine-route hits than at 0.65.

```bash
uv run python -m experiments.v4_cut capture DATASET [--out FILE]
uv run python -m experiments.v4_cut score CAPTURE... [--out FILE]
uv run python -m experiments.v4_cut confirm SCORE SWEEP [--out FILE]
```

## Abstractions

Stage 3 of the [abstractions design](../docs/backlog/abstractions-design.md), arm (i)
([its entry](./logs/2026-12-12-abstractions-company-size.md)), by
`experiments/company_size.py`: no model, no embedder, no judge. `pin` fixes the set from the
p6 field replay's archive (its review files' labels, its sweep groups' and saved checks'
units) before any store is read; `run` reads each trial home's store at its build of the
swept commit, read-only, and computes each item's company as `search` keeps it (the largest
bucket of the unit's statement-run hashes, through `Store.runs_by_fingerprint`), then
applies the entry's rule. The homes, builds and floor are in
`configs/abstractions-company.toml`; the homes are outside this tree, and each is the trial
home of a public repository.

```bash
uv run python -m experiments.company_size pin ITEMS_OUT
uv run python -m experiments.company_size run ITEMS CONFIG OUT [--table TABLE_OUT]
```

Stage 4 ([its entry](./logs/2026-12-13-abstractions-families.md)), by
`experiments/families_found.py`: no model, no embedder, no judge. `pin` freezes the known,
named and sibling sets and the hand read's draw from the p6 trial repeat's archive, read in
place, and reads each unit at its clone's swept commit; `run` calls the built families stage
(`toki.stages.families.family_facts`) from each listed unit through `GitRepo` and
`MultiParser`, once per arm, and writes the families (`families.json`), the entry's counts
(`metrics.json`) and the hand read's pooled groups without their arm
(`hand-read-groups.md`), with the arm map apart (`hand-read-arms.json`). The clones, commits,
per-project configs and arms are in `configs/abstractions-families.toml`; the clones are
outside this tree, each of a public repository. After the blind hand read, `shares` joins
the reader's classes (`hand-read-classes.md`) to the arm map and writes each arm's share of
sibling and unrelated groups (`hand-read-shares.json`).

```bash
uv run python -m experiments.families_found pin CONFIG SETS_OUT
uv run python -m experiments.families_found run SETS CONFIG OUT_DIR
uv run python -m experiments.families_found shares RUN_DIR
```

## Log

[`logs/README.md`](./logs/README.md) indexes every entry: its question, outcome and the
setting or ADR it decided. It is not an entry; add its row with each new entry.

One file per entry in `logs/`, named `YYYY-MM-DD-<experiment>-<slug>.md` (`e1`…`e4`;
`phase1` for a setting of `src/toki/configs/v1.toml` that no E-experiment owns, such as the starting
`embedding_threshold` and the judge model; `fragment` for fragment detection; `judge` for a
judge prompt; `sweep` for the full-repo sweep (`docs/backlog/sweep-design.md`);
`abstractions` for the abstractions design (`docs/backlog/abstractions-design.md`); or
`baseline` for a run that decides nothing), with each run's output beside it in
`logs/runs/<entry name>/<arm>.json`, or `<arm>-<dataset>.json` when the entry runs its
arms on more than one dataset, or under the tool's own name when one run writes every arm
(E3's `grid.json` and `rows.json`). An output too large to commit
as it stands may be gzipped (`<arm>.json.gz`); the entry says so. An entry is never edited: a correction is a new entry
that names the one it corrects. One exception: a link whose target is later renamed or
deleted is pointed at its new place (the record that closed a deleted backlog entry, say),
with its text and the prose unchanged. A setting in a committed config cites the entry that chose
it. Each entry has these sections:

1. **Question** — what the experiment decides, and the decision rule, written before the run.
2. **Arms** — each arm and what differs between them.
3. **Dataset snapshot** — the target and commit, each dataset's name and version (and the
   seeds version it came from).
4. **Config** — the full config of each arm: its file and `version`, and the run output's
   `config` block.
5. **Metrics** — recall, precision and localisation per arm (or the dataset's own metric,
   such as MAP@R for POJ-104), from the run outputs, plus any swept threshold.
6. **Decision** — what was chosen, and why, applying the rule from the question.
