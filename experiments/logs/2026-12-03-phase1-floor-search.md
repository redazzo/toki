# Phase 1: F4's statement floor at 5 and at 4, v1 search alone

Scores what lowering `min_statements` (F4's statement floor, `config/v1.toml`, "Not tested in
phase 0; v0's values") from 5 to 4 finds and costs on
[fragments-real-v1](./2026-12-02-fragment-real-set.md), with v1's search alone (no windows:
[ADR-0016](../../docs/decisions/0016-no-statement-windows.md)) and no judge call, and reads
the same two floors on hono's phase 0 retrieval sets and on the sweep's counts. On branch
`test/small-functions`, uncommitted, on top of `a4b6745`. The Question was written before any
run. A pass here earns a judged run of what the lower floor adds; it changes no setting.

## Question

In [the fragment search](./2026-12-02-fragment-real-search.md) 34 of the 50 misses were
copies in a function under 5 statements, neither indexed nor checked. Does a floor of 4 find
them without crowding out what floor 5 finds, and at a cost per patch the judge can bear?

**What the recovery figure can and cannot show.** The set's harvest seeds every copy at 4
statements (`RUN = 4` in `experiments/fragment_harvest.py`), so none is shorter, and all 34
drops are 4-statement functions. Floor 4 admits every one of them by construction, and it was
chosen after reading this set's misses, held-out part included: the recovery is in-sample. It
shows that the floor is the cause and that search does not then lose those copies (to the
0.65 cut, or to crowding in the top 10); it does not show how often real copies are this
short, and nothing here measures floors under 4. The deciding evidence is the cost, here, and
the judged precision of what floor 4 adds, in the run this one gates.

The rule (decision D3 of the small-functions effort), arm `floor4` read against arm `floor5`
of the same run, over the `duplication` cases (held-out and development parts together), each
arm excluding a case whose own control it finds, as in
[Fragment retrieval](../README.md#fragment-retrieval). The constants are `floor_search.py`'s
`RECOVERY`, `LOST`, `COST` and `DIFF_COST`:

1. **Recovery.** Of `floor5`'s `dropped by F4` cases that `floor4`'s own controls do not
   exclude, `floor4` finds **at least 80%**, and `floor4` loses **at most 1** case that
   `floor5` finds (1 is run-to-run drift).
2. **Index-side cost.** The mean, over the control patches of the `duplication` cases, of the
   function pairs `floor4` hands on and `floor5` does not is **at most 1.0 on each
   repository** (the limit of the fragment search).
3. **Diff-side cost**, which the controls barely reach (only 4 of the 110 control patches put
   a 4-statement function on the diff side). Each function `floor4` newly admits to the index
   is searched as a diff that touches it would search it, with its own sub-blocks, their own
   ids excluded, on `floor4`'s index; so is a seeded sample of the same size of the functions
   of 5 statements or more. The mean number of other functions a newly admitted function's
   pairs reach is **at most the sample's mean plus 1.0, on each repository**.

Outcome: all three hold: go on to the judged run of what floor 4 adds. Any fails: stop and
ask; the effort then ends without a product change.

Reported, not ruled on: survival of each arm, with and without exclusions; the exclusions each
arm makes; by repository, part and label (worth acting on or not), and form; the miss reasons;
pairs `floor4` drops that `floor5` hands on, per control and plant patch; added pairs on the
plant patches; index size and build time per arm (N2). Two readings outside the set, under
each arm, with no judge call:

- **Retrieval on hono's `reimpl-v1` and `reimpl-v2`** (`experiments/runner.py --retrieval`):
  hits kept, and whether E4's four misses that stage 2 dropped (v1 `r039`; v2 `r004`, `r039`,
  `r065`) are now found. `embedding_threshold` 0.65 was fitted at floor 5 with every hit of
  these sets kept, so a hit `floor4` loses on them, beyond one per set (drift), is flagged for
  the user.
- **The sweep on hono** (step 2's scope and deliberate-copies file): in-scope units, groups
  formed and queued, and the judge calls `yotadiff sweep` would make, within
  `sweep_judge_budget` (300) and without a budget, through a judge that answers without a
  model. Where `floor5` stays within 300 calls and `floor4` passes it, that is flagged for the
  user before any config change (the effort's D7), not raised unasked.

A figure within one case or one pair of a bar is said to be so.

## Arms

- *floor5* (the baseline, re-run the same day): `min_statements` 5, `min_block_statements` 3.
- *floor4*: `min_statements` 4, `min_block_statements` 3. Nothing else differs.

On the set, one run of `experiments/floor_search.py` per arm (`--arm floor5`, `--arm floor4`);
each arm builds its own index of each synthetic base. On hono, `experiments/runner.py
--retrieval` per arm and dataset, and `experiments/floor_sweep.py` per arm.

## Dataset snapshot

- fragments-real-v1 (`experiments/datasets/fragments-real-v1/`, every file checked against
  its `manifest.json` by the script): typeorm `1.1.3` @ `7a2707cb`, mikro-orm `v7.2.13` @
  `0b67de86`, ionic-framework `v9.0.14` @ `0bd03908`, each indexed at its synthetic base,
  which the script makes from `base.patch` and checks against the dataset's `target.commit`.
- reimpl-v1 and reimpl-v2 (`experiments/datasets/`), hono `v4.13.19` @ `676c8f80`.
- The sweep: hono @ `92f4a6f5` (`676c8f80` plus the sweep file only), the commit and clone
  (`.cache/targets/hono-sweep-step2`) of [sweep step 2](./2026-11-30-sweep-step2-hono.md).

## Config

- On the set: `config/v1.toml` as `floor_search.arm_config` makes it (`runner.retrieval_config`
  with the arm's floor): versions `v1-retrieval-floor5` and `v1-retrieval-floor4`; `top_k`
  10, `embedding_threshold` 0.65. Each output's `config` block holds the full mapping.
- Retrieval on hono: `config/v1.toml` (*floor5*, run as `v1-retrieval`) and
  [`experiments/configs/phase1-floor4.toml`](../configs/phase1-floor4.toml) (*floor4*, `v1`
  with `min_statements` 4, version `v1-floor4`, run as `v1-floor4-retrieval`).
- The sweep: [`experiments/configs/v1-sweep-hono.toml`](../configs/v1-sweep-hono.toml)
  (*floor5*) and
  [`experiments/configs/phase1-floor4-sweep-hono.toml`](../configs/phase1-floor4-sweep-hono.toml)
  (*floor4*, the same with `min_statements` 4, version `v1-sweep-hono-floor4`).

## Metrics

Runs of 2026-12-03 on the RTX 3050 Laptop (4 GB), Qwen3-Embedding-0.6B in bf16, torch
2.15.0, transformers 5.23.0; `experiments/floor_search.py` SHA-256
`7b11a6e827694b559904fc23cdabf20f81cd0bcb0008cd5fceb2c59dcb7482b2`,
`experiments/floor_sweep.py` SHA-256
`1eff564048f866d32c0b0b25bb2126eb446432f3c9139f40ebf355e689b1ba7f`. The manifest check
passed (all but `fragment_cases.py` and `config/v1.toml`, which have changed since the freeze
without changing the set; the script first checked them too and refused, fixed before any
scoring) and each base came out at the dataset's `target.commit`. Every index was built
afresh. Outputs in
[runs/2026-12-03-phase1-floor-search/](./runs/2026-12-03-phase1-floor-search/):
`floor5/` and `floor4/` (one file per repository), `summary.json` (SHA-256
`3f4120156f01c3d12d2d4cba2d36c1e6b248cd2fee14ec73de0695f65d7a35cc`),
`<arm>-retrieval-reimpl-v1.json`, `<arm>-retrieval-reimpl-v2.json` and
`<arm>-sweep-hono.json`.

*floor5* gives v1's figures of [the fragment search](./2026-12-02-fragment-real-search.md)
exactly (75 of 126 after 36 exclusions; 107 of 162 with none; misses: dropped by F4 34,
outside top 50 10, below cut 5, outside top 10 2).

**The rule.** `outcome` is `stop`, on part 2 alone:

| Part | Bar | Reading | Holds |
|---|---|---|---|
| 1. Recovery | ≥ 80% of the drops not excluded; ≤ 1 case lost | 29 of 34 (0.853; none excluded by *floor4*'s controls); 0 lost | yes |
| 2. Index-side cost, typeorm | ≤ 1.0 | 0.839 (26 pairs, 31 patches) | yes |
| 2. Index-side cost, mikro-orm | ≤ 1.0 | 0.674 (29 pairs, 43 patches) | yes |
| 2. Index-side cost, ionic-framework | ≤ 1.0 | **1.472** (53 pairs, 36 patches; max 10) | **no** |
| 3. Diff side, typeorm | new ≤ sample + 1.0 | 7.597 against 10.095 (201 functions each) | yes |
| 3. Diff side, mikro-orm | | 5.081 against 8.566 (173) | yes |
| 3. Diff side, ionic-framework | | 6.646 against 8.246 (268) | yes |

The ionic-framework failure is beyond drift: the bar allows 36 added pairs over its 36 control
patches, and *floor4* adds 53. Without its largest patch (`ionic-framework-d064`, 10 pairs) the
mean is still 1.229. Overall the index-side mean is 0.982 over 110 patches, 108 added pairs
against a bar total of 110, two pairs under; the bar is per repository.

**Survival** (`duplication` cases):

| | Cases (excluded) | Found | Survival | Wilson 95% |
|---|---|---|---|---|
| *floor4* | 128 (34) | 106 | **0.828** | 0.753–0.884 |
| *floor5* | 126 (36) | 75 | 0.595 | 0.508–0.677 |
| *floor4*, nothing excluded | 162 | 136 | 0.840 | 0.775–0.888 |
| *floor5*, nothing excluded | 162 | 107 | 0.660 | 0.585–0.729 |

*floor4* recovers 29 of the 34 drops (typeorm 11 of 13, ionic-framework 18 of 21), all 14
labelled worth acting on among them; the 5 it misses are labelled not worth (typeorm-d027,
ionic-framework-d063, -d099, -d102 outside the top 50; typeorm-d059 below the cut). It loses
no case *floor5* finds. Its misses: outside top 50 14, below cut 6, outside top 10 2.

**Exclusions.** *floor5* excludes 36 cases, *floor4* 34: the same, less typeorm-d017 and
-d040, whose controls *floor4* no longer finds because the right pair falls outside the top
10. Both cases' plants are found by both arms. This is the only crowding seen: no plant's
right pair is pushed out of the top 10.

**Readings, *floor4* / *floor5* survival (cases after exclusion):**

| Reading | *floor4* | *floor5* |
|---|---|---|
| typeorm / mikro-orm / ionic-framework | 0.881 (42) / 0.828 (29) / 0.789 (57) | 0.600 (40) / 0.828 (29) / 0.474 (57) |
| Held out, worth / not | 0.896 (48) / 0.595 (37) | 0.681 (47) / 0.324 (37) |
| Development, worth / not | 1.000 (22) / 0.905 (21) | 0.810 (21) / 0.667 (21) |
| Verbatim / renamed | 0.972 (36) / 0.772 (92) | 0.743 (35) / 0.538 (91) |

**Pairs per patch, *floor4* against *floor5*:** control patches added 0.982 (max 10), dropped
0.445; plant patches added 2.123 (max 22), dropped 0.284. Plant patches per repository,
added: typeorm 2.292, mikro-orm 0.760, ionic-framework 3.062.

**Index size and build time** (functions / blocks, seconds on the GPU): typeorm 1070 → 1271
(+19%) / 1929, 108 → 115 s; mikro-orm 1315 → 1488 (+13%) / 2346, 105 → 109 s;
ionic-framework 1063 → 1331 (+25%) / 1483, 78 → 84 s. The function counts are those S0's
probe predicted.

**Retrieval on hono** (`--retrieval`, no judge):

| Set | Arm | Hits / cases | Recall@1 | Flags |
|---|---|---|---|---|
| reimpl-v1 | *floor5* | 117 / 118 | 0.975 | 627 |
| reimpl-v1 | *floor4* | 117 / 118 | 0.975 | 680 |
| reimpl-v2 | *floor5* | 114 / 117 | 0.932 | 622 |
| reimpl-v2 | *floor4* | 115 / 117 | 0.932 | 672 |

No hit is lost on either set. Of E4's four stage-2 misses, *floor4* finds reimpl-v2 `r004`
(rank 1); v1 `r039` and v2 `r039`, `r065` are still dropped before search (`units_checked`
0), so they are under 4 statements too. Flags (pairs handed on) rise 8% on both sets.

**The sweep on hono** (no model; `budget` and `unbounded` gave the same figures, so neither
arm comes near `sweep_judge_budget` 300):

| Arm | Functions indexed / in scope | Queued groups (copies block, near-copies block, near-copies function) | Judge calls | Deliberate entry left out |
|---|---|---|---|---|
| *floor5* | 317 / 311 | 67 (11, 24, 32) | 98 | 38 pairs, 25 groups |
| *floor4* | 374 / 368 | 71 (11, 24, 36) | 103 | 43 pairs, 28 groups |

*floor5* gives step 2's scope, queue and call count
([2026-11-30](./2026-11-30-sweep-step2-hono.md)). *floor4* adds 4 near-copy function groups
and 5 calls; blocks do not move.

## Decision

**Go on to the judged run, overriding the rule.** Decided by the user, 2026-12-03, on the
figures above. Parts 1 and 3 of the rule hold: floor 4 finds 29 of the 34 drops and loses no
case, and the functions it newly admits reach fewer pairs than the sample of functions at 5
statements or more on every repository. Part 2 fails on ionic-framework: 1.472 added pairs per
control patch against a bar of 1.0 (1.229 without `ionic-framework-d064`), beyond drift;
typeorm (0.839) and mikro-orm (0.674) hold. On hono no hit is lost, and the sweep stays far
under `sweep_judge_budget` (103 calls against 98).

By that rule, written before the run, the result was to stop. The user chose to go on
despite the failed bar: this overrides the rule. Whether floor 4's added pairs cost precision
(N1) is left to the judged run's harm test (the effort's D4), which decides. No setting changes
here.
