# Fragment detection: what stage 4 finds of the real copied fragments, with and without windows

Scores the search, with the window pair cap in place, on
[fragments-real-v1](./2026-12-02-fragment-real-set.md): does v1's search find the real copied
fragments, and do statement windows add enough of them, at a bearable cost on each
repository, to be worth judging? On branch `test/copied-fragments`, uncommitted, on top of
`b59f5d9`, with the cap of [2026-12-02-window-pair-cap](./2026-12-02-window-pair-cap.md) in
`stages/search.py`. No judge calls. The Question was written before any scoring run.

## Question

Windows earn a judged run (the effort's next step) only if search hands the judge the right
pair for nearly every real copied fragment, and adds few pairs where there is no copy. The
rule (the effort's decision D6), read over every `duplication` case of fragments-real-v1
(verbatim and renamed, held-out and development parts together, 162 cases); nothing is tuned
on the set, and no setting is varied:

1. **Survival with windows ≥ 90%** (point estimate; the 95% Wilson interval beside it). A case
   survives when, after the cap, search hands on a right pair: one from v1's search (a unit
   overlapping the copy against a unit overlapping the donor, at `top_k` and
   `embedding_threshold`), or a function pair that `search_windows` handed on and that a right
   window hit at or above `window_threshold` 0.75 put forward (a diff window overlapping the
   copy against an index window overlapping the donor). A case whose control is found the same
   way is excluded, as in [Fragment retrieval](../README.md#fragment-retrieval): there the pair
   is found without the copy. A case without a control is never excluded.
2. **Cost ≤ 1.0 on each repository**: the mean, over the control patches of the `duplication`
   cases, of the function pairs windows add (handed on with a window score, of two functions v1
   has no function pair of; `fragment_built_check.Built.added`, the "added" reading), after
   the cap, per repository.

Outcome: both hold and v1 alone (the same survival with v1's pairs only, its own controls
excluding) is below 90%: windows go on to the judged run. Either fails: stop and ask before any
judge call. v1 alone at or above 90%: windows add nothing on real fragments; stop and ask (the
removal branch, with no judge call spent).

Reported, outside the rule: v1 alone; both survivals with no case excluded; by part, by
repository, by form, by patch shape (`added`, `new`), by label (worth acting on or not), for
cases with `sub_blocks` 0; the `edited` part apart (23 cases; a pass there says nothing certain
about edited copies, a fail on the duplications still decides); why each windows miss is
missed (dropped by F4, no right window hit, below the cut, or cut by the cap); the right
pair's rank among the pairs its function's windows put forward (the order the cap cuts); the
cost on plant patches and how many pairs the cap cut. Run-to-run drift of the embedding moved
about one pair in a few hundred patches on hono
([2026-12-02-window-pair-cap](./2026-12-02-window-pair-cap.md)); a figure within one case of a
bar is said to be so.

## Arms

One run of `experiments/fragment_real_search.py`; each patch goes through stages 1–4 once, and
both readings come from it:

- *v1*: `search`'s pairs only (the windows' pairs ignored).
- *Windows*: `search_windows`' pairs, with the cap (at most `top_k` added pairs per new
  function, best window first).

## Dataset snapshot

fragments-real-v1 (`experiments/datasets/fragments-real-v1/`, every file checked against its
`manifest.json` by the script): typeorm `1.1.3` @ `7a2707cb`, mikro-orm `v7.2.13` @ `0b67de86`,
ionic-framework `v9.0.14` @ `0bd03908`, each indexed at its synthetic base, which the script
makes from `base.patch` and checks against the dataset's `target.commit`.

## Config

`config/v1.toml` as a retrieval config (`runner.retrieval_config`, version `v1-retrieval`),
with `windows_enabled = true` and `window_threshold = 0.75` (the 2026-11-25 built check's);
`top_k` 10 (so the cap is 10), `embedding_threshold` 0.65. The run output's `config` block
holds the full mapping.

## Metrics

One run, 2026-12-02, on the RTX 3050 Laptop (4 GB), Qwen3-Embedding-0.6B in bf16, torch
2.15.0, transformers 5.23.0; `experiments/fragment_real_search.py` SHA-256
`77117d3efb2fdefc60d94186f49c7f30ff46d3159bed9ddc70e1328d60734508`, `stages/search.py` with
the cap SHA-256 `53feea91010266b7128e014c54ce6389a5e64db578153dd5704bcc0ea54c94ee`. The
manifest check passed and each base came out at the dataset's `target.commit`. The cap check
in the script (the pairs handed on are the capped candidates) held on all 314 patches. Outputs
in [runs/2026-12-02-fragment-real-search/](./runs/2026-12-02-fragment-real-search/):
`typeorm.json`, `mikro-orm.json`, `ionic-framework.json` and `summary.json` (SHA-256
`75c573e1dd308c60dc839f33ca1acca61474411b72f7c33510a353ce03cae602`).

Index sizes (functions / blocks / windows): typeorm 1070 / 1929 / 5739, mikro-orm
1315 / 2346 / 6898, ionic-framework 1063 / 1483 / 3842.

**The rule, over the 162 `duplication` cases.** `outcome` is `stop`, on both parts:

| | Cases (excluded) | Found | Survival | Wilson 95% |
|---|---|---|---|---|
| Windows, after the cap | 126 (36) | 76 | **0.603** | 0.516–0.684 |
| v1 alone | 126 (36) | 75 | 0.595 | 0.508–0.677 |
| Windows, nothing excluded | 162 | 110 | 0.679 | 0.604–0.746 |
| v1 alone, nothing excluded | 162 | 107 | 0.660 | 0.585–0.729 |

| Cost: added pairs per control patch | Patches | Mean | Max | Cut by the cap |
|---|---|---|---|---|
| typeorm | 31 | **1.290** | 9 | 0 |
| mikro-orm | 43 | **1.651** | 17 | 4 pairs, 2 patches |
| ionic-framework | 36 | 0.500 | 5 | 0 |

Survival with windows is 30 points under the bar, far beyond drift (one case is 0.8 points);
typeorm and mikro-orm are over the cost limit by 9 and 28 pairs in total, also beyond drift.

**Windows add 1 case of 162.** Three cases are found by windows and not by v1 (ranks 3, 3
and 4 among their functions' window pairs); two of them are cases whose control v1 finds, so
one counts under the rule. The 50 misses with windows: `dropped by F4` 34, `no right window hit` 12, `below cut` 4,
`cut by the cap` 0. The 34 F4 drops are typeorm 13 and ionic-framework 21 (none on mikro-orm);
in 21 of them the donor function spans at most 8 lines, so a copy of 4 statements is most of a
function under `min_statements` 5, neither indexed nor checked, and with no windows either
(windows are made from functions that pass F4). Every one of the 36 exclusions is a control
that v1 finds: the host and donor functions are paired without the copy (mikro-orm 21,
typeorm 8, ionic-framework 7).

**Readings, windows / v1 survival (cases after exclusion):**

| Reading | Windows | v1 |
|---|---|---|
| Held out (84) | 0.536 | 0.524 |
| Development (42) | 0.738 | 0.738 |
| typeorm (40) / mikro-orm (29) / ionic-framework (57) | 0.600 / 0.828 / 0.491 | 0.600 / 0.828 / 0.474 |
| Verbatim (35) / renamed (91) | 0.743 / 0.549 | 0.743 / 0.538 |
| Patch shape `added` (59) / `new` (67) | 0.593 / 0.612 | 0.593 / 0.597 |
| Worth acting on (68) / not (58) | 0.721 / 0.466 | 0.721 / 0.448 |
| `sub_blocks` 0 (107) | 0.561 | 0.561 |

**The `edited` part (23 cases, outside the rule):** windows 0.800 (16 of 20, 3 excluded;
Wilson 0.584–0.919), v1 0.600; nothing excluded, 19 of 23 against 14 of 23. Its control cost:
typeorm 1.833, mikro-orm 1.625, ionic-framework 1.000; its plant patches are where the cap
cut (2 typeorm patches, 2 pairs; 1 mikro-orm patch, 18 pairs).

**Plant patches' cost** (duplications): typeorm 1.188, mikro-orm 1.520, ionic-framework
0.969 added pairs a patch; the cap cut nothing on them.

## Decision

**Windows do not work on real copied fragments; they are removed.** Decided by the user,
2026-12-02, on the figures above. The rule fails on both parts: survival with windows is
0.603 (76 of 126), far under 0.9, and control cost is over 1.0 on typeorm (1.290) and
mikro-orm (1.651). Windows add one case over v1 (0.595, 75 of 126), well inside run-to-run
drift's reach of a case, at a cost of about one to one and a half extra pairs per patch. No
judge calls are spent on the set: a pass under the judge could not rescue a search that
hands on almost nothing new (the plan's S5 is skipped). ADR-0008 is superseded by ADR-0016,
and `windows_enabled`, statement windows in the index and `search_windows` are removed.

The misses are not mostly a windows problem: 34 of the 50 are copies whose donor function is
under `min_statements` 5 and so is never indexed. That limit holds v1 back as much, and is
taken up as its own effort (finding copies in small functions), not here. The `edited`
part's better showing for windows (0.800 against 0.600) sits outside the rule, on 20 cases,
with control cost over 1.0 on two repositories, and does not change the decision.
