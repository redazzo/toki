# Fragment detection: hash proof's yield and cost, whole units against runs

Hash match v2, for the hash-proof plan (backlog "Prove copies by normalised hash before the
judge"). How many of the short copies spec F4 drops does an equal normalised hash reach, as
whole units or as statement runs within units, and what do its pairs cost in judge calls on
larger public repositories, mirrors counted in? On branch `feat/hash-proof`, on top of
`0e2f9eb`. No judge call and no embedding model: the measurement is deterministic. The
Question, the Arms, the Dataset snapshot and the Config were committed before any run;
Metrics and Decision were added after it.

## Question

[The floor search](./2026-12-03-phase1-floor-search.md) found that 34 of
`fragments-real-v1`'s copies are dropped by F4's statement floor (all in 4-statement
functions), 14 of them labelled worth acting on; [the judged run](./2026-12-03-phase1-floor-judged.md)
found `p1` made 2 of those 14 actionable. An equal normalised hash would pair them without a
cosine. This entry measures, before anything is built:

- **yield**: which of the 34 drops, and of the 14 worth copies, a hash reaches;
- **cost**: the pairs a hash adds a patch, counted as the judge would get them.

It also settles, by the rule below, the scope (whole units or runs, decision D1 of the effort)
and the size floor (D2). Precision is not measured here; the judged comparison is the next
entry's.

**What the yield can and cannot show.** The set was harvested by an equal run of 4 statements
with at least 20 named nodes (`experiments/fragment_harvest.py`), so the run arm reaches every
case at floor 20 by construction, and its yield shows only that segmentation does not lose
them. The unit arm's yield is not by construction: a unit hash takes in the whole unit,
signature included, so it reaches a drop only when both functions are equal as wholes. Size
alone bounds the yield half before any run: the 14 worth copies have 25, 25, 30, 34, 34, 34,
34, 37, 37, 37, 42, 74, 74 and 176 named nodes, so floor 40 reaches at most 4 of them and
fails, floor 30 at most 12, floor 20 at most 14.

**Hash and size.** A span's `fingerprint` from stage 2 (`prepare`): identifiers numbered by
first use within the span, literals by type, comments and layout dropped, SHA-256. Its size is
its named nodes (`named_nodes`, the sum over its statements; a function's signature is not
counted). A pair is **verbatim** when the token texts of its two spans are equal, else
**renamed**.

**Arms.** Each at node floors 20, 30 and 40, applied to both spans of a pair:

- **unit**: every function and sub-block at the base, of any statement count (F4's statement
  floors lifted; `exclude_globs` kept); a diff unit pairs with an index unit of equal hash at
  its own level (function with function, block with block).
- **run**: every run of 4 consecutive flat statements, stride 1, of every function and every
  sub-block (`statement_runs` with `any_level`; a function of exactly 4 statements is one
  run). Runs over sub-blocks reach code inside callbacks, which a function's flat statements
  do not. A run belongs to the function it sits in, and a sub-block's run that is also its
  function's (same lines, same hash) is kept once. Runs pair at any level.

The diff side is the head's spans over a changed line; the index side is every span at the
base. A match whose unit, or whose function, the diff replaces (`DiffUnits.excluded`) is left
out, and the pairs it would have made are counted apart (H17). Diff spans are not paired with
each other: a plant or control patch adds one region.

**Counting a pair as the judge would get it.** Per diff function and bucket (the index spans
of one hash), one index function is taken: the one in the same module (`module_of`, the F14
fallback) first, then the one sharing the most directories, then by path (D11's one per
bucket). Then every bucket between the same diff function and index function is merged into
one pair, so equal runs at consecutive starts, and a sub-block's pair beside its function's,
count once. On a plant patch, a pair is **right** when a bucket it came from holds a span pair
that `runner.is_right` accepts (the index span overlaps the case's original and the diff span
its planted lines); the member the cap took stands in for the original, and the right pair is
left out of the cost. On a control patch every pair counts. A case is **reached** at an arm and
floor when some span pair, before the cap, is right.

**The patches.** Every case's plant patch and, where it has one, its control patch, both
kinds (`duplication` and `edited`), on each repository's synthetic base:

| Repository | Cases (duplication / edited) | Plant patches | Control patches | Patches |
|---|---|---|---|---|
| typeorm | 54 (48 / 6) | 54 | 37 | 91 |
| mikro-orm | 60 (50 / 10) | 60 | 51 | 111 |
| ionic-framework | 71 (64 / 7) | 71 | 41 | 112 |
| hono (comparison) | `partial-v1` 100, `fragments-v1` 205, `fragments-v2` 267 | 572 | 205 | 777 |

The 34 F4 drops are the floor search's `floor5` cases whose miss is `dropped by F4` (typeorm
13, ionic-framework 21, mikro-orm none); the 14 worth copies are those labelled worth among
them.

**Rule** (decision D4 (a) and (b) of the effort, D2's pick and D1's scope; constants `YIELD`,
`COST`, `FLOORS` in `experiments/hash_proof.py`). For each arm and floor:

- **(a) Yield**: the arm reaches at least **10 of the 14** worth copies among the 34 drops.
- **(b) Cost**: the mean hash pairs a patch, over that repository's plant and control
  patches, counted as above, is **under 1.0 on each** of typeorm, mikro-orm and
  ionic-framework, mirrors in. Not their average: the floor search failed on
  ionic-framework alone.

An arm's floor is the highest of 40, 30 and 20 at which it meets (a) and (b); none, and the arm
fails. **D1**: the unit arm is taken if it has a floor; it is also taken, and the outcome is a
fail, if it meets (a) at some floor but fails (b) at every such floor. Otherwise the run arm is
taken, with its floor. **Outcome**: pass, with the arm and floor taken; or fail, which leaves
the decision with the user (with both arms' yield and cost side by side).

1.0 is the floor search's bar. Hash match's bar was 0.5 a patch (pooled, on hono, counted
before merging); hono's figure is reported beside it, not ruled on. A figure within one pair
of a bar is said to be so.

**Reported, not ruled on:**

- each arm's reach on the 34 drops, the 14 worth copies and all duplications, and whether the
  cap's pick kept the original;
- the 14 worth copies by donor, part and form, with the 5 the user's audit flipped marked;
- per repository, arm and floor: pairs a patch at the mean, 95th percentile (nearest rank)
  and maximum; the mirror pairs among them (a side under typeorm's driver or codemod
  templates, or hono's adapter mirror; mikro-orm and ionic-framework have no tree marked);
  verbatim pairs; control hits; the spread of the buckets the pairs came from;
- the pairs a patch under a total cap of 3, 5 and 10 a diff function, largest span first,
  and the right pairs each cap cuts (for D11);
- each repository's own functions read as if newly added: the other functions their spans
  pair with, counted the same way, and the spread of bucket sizes over the whole index;
- the pairs that matches against `excluded` ids would have made (H17);
- what `named_nodes` leaves out (H25): units with no statement, or with statements of no
  named node, by level; the mean share of a function's tokens outside its statements.

## Arms

As in the Question, run by `experiments/hash_proof.py` (`experiments/README.md`, "Hash
proof"), one run, on the CPU. The script and the code it measures were frozen before it
(SHA-256):

- `experiments/hash_proof.py` `6629db78896a59f25603b64f55c6d95f41b81bdfe4ad7da5b5723793c5a05421`
- `experiments/statement_runs.py` `620faa736854d5d2a97c41c3a1f87dccb8646e1572c2e3fbc42c25b11a87d079`
- `experiments/hash_match.py` `d339964b2e712285c8a4355366cbe1182e291cccf160fb8d32d545ea65abc447`
- `experiments/floor_search.py` `7b11a6e827694b559904fc23cdabf20f81cd0bcb0008cd5fceb2c59dcb7482b2`
- `experiments/fragment_harvest.py` `779872a610549848fe728babeb3ecb915dd99865a4eb96fbbc8e96cdfc6feeba`
- `src/yotadiff/adapters/ts_parser.py` `7172baaca372e241b50c2494a0110ddc171bc3dca83fa49f34b68115e70f77ad`
- `src/yotadiff/stages/prepare.py` `0f6b52f8fca07330c885f3ab701044b83adde40dd5ddc8ad957d8a1e04e25084`
- `src/yotadiff/stages/map_units.py` `bba5b39a744862d71c4b0107434e31ca260c71aa6f8d2683330c6344acde2fc0`
- `config/v1.toml` `6707fab0ed0998da83b1d7239d89be15fc9f5b915b11edc789484ac379d7478b`

## Dataset snapshot

- `fragments-real-v1` (`experiments/datasets/fragments-real-v1/`, checked against its
  `manifest.json` by the script): typeorm `1.1.3` @ `7a2707cb`, mikro-orm `v7.2.13` @
  `0b67de86`, ionic-framework `v9.0.14` @ `0bd03908`, each at its synthetic base, which the
  script makes from `base.patch` and checks against the dataset's `target.commit`.
- hono `v4.13.19` @ `676c8f80` with `partial-v1`, `fragments-v1` (and its controls) and
  `fragments-v2`.
- The F4 drops: `runs/2026-12-03-phase1-floor-search/floor5/`.

All four repositories are public (ADR-0014); nothing is sent to a model.

## Config

`config/v1.toml` (version `v1`), with F4's statement floors at 1 for hashing; each output's
`config` holds the full mapping.

## Metrics

One run of 2026-12-03 on the CPU, 96 seconds for all four repositories; the frozen files
matched the hashes above and the manifest check passed. Outputs in
[runs/2026-12-03-fragment-hash-proof-yield/](./runs/2026-12-03-fragment-hash-proof-yield/):
`typeorm.json`, `mikro-orm.json`, `ionic-framework.json`, `summary.json` (SHA-256
`e6d2d4b7a6c5cd46dc33e2e1535ddda1ea520896f22b36d3d2f9bf57b3f9c837`) and `hono.json.gz`
(3.7 MB as written, gzipped after the run to 80 kB; a rerun of the script writes
`hono.json` again). Index sizes, units / runs: typeorm 9,381 / 13,145, mikro-orm 10,322 /
15,372, ionic-framework 7,355 / 9,112, hono 2,940 / 3,853.

**The rule.** `outcome` is `pass`: the **run arm at floor 30**.

| Arm @ floor | Worth copies reached (of 14) | typeorm | mikro-orm | ionic-framework | (a) | (b) |
|---|---|---|---|---|---|---|
| unit@20 | **9** | 0.132 | 0.090 | 0.098 | no, one short | yes |
| unit@30 | 7 | 0.110 | 0.081 | 0.071 | no | yes |
| unit@40 | 3 | 0.066 | 0.036 | 0.045 | no | yes |
| run@20 | 14 | 0.253 | 0.081 | 0.116 | yes | yes |
| **run@30** | **12** | **0.242** | **0.063** | **0.089** | **yes** | **yes** |
| run@40 | 4 | 0.121 | 0.054 | 0.045 | no | yes |

The cost columns are hash pairs a patch (91, 111 and 112 patches). The unit arm has no floor:
it reaches 9 of the 14 at floor 20, one case under the bar, and fewer above. So D1 takes the
run arm, whose highest passing floor is 30. Every arm is far under the cost bar on every
repository; cost does not decide anything here, yield does.

**Yield**, cases a right hit reaches before the cap:

| Arm @ floor | F4 drops (of 34): typeorm / ionic-framework | Worth: typeorm / ionic-framework | Duplications: typeorm / mikro-orm / ionic-framework |
|---|---|---|---|
| unit@20 | 6/13, 15/21 | 1/5, 8/9 | 21/48, 12/50, 19/64 |
| unit@30 | 2/13, 12/21 | 1/5, 6/9 | 11/48, 8/50, 15/64 |
| unit@40 | 0/13, 4/21 | 0/5, 3/9 | 8/48, 7/50, 6/64 |
| run@20 | 13/13, 21/21 | 5/5, 9/9 | 47/48, 44/50, 57/64 |
| run@30 | 8/13, 17/21 | 5/5, 7/9 | 35/48, 35/50, 42/64 |
| run@40 | 1/13, 8/21 | 1/5, 3/9 | 17/48, 28/50, 28/64 |

The run arm at 20 reaches all 34 drops, by construction (the Question). The unit arm reaches
21 of 34 at 20: ionic-framework's short copies are mostly whole equal functions (15 of 21),
typeorm's mostly not (6 of 13). Over all duplications the unit arm reaches 52 of 162 at 20, the
run arm 148.

**The 14 worth copies**, reached at unit@20 / unit@30 / run@20 / run@30 (✓ or ·); flipped by
the user's audit marked *f*:

| Case | Part | Group | Form | Nodes | Donor | u20 | u30 | r20 | r30 |
|---|---|---|---|---|---|---|---|---|---|
| typeorm-d013 | held out | 3 | renamed | 42 | `EntityManager.getId` | · | · | ✓ | ✓ |
| typeorm-d042 *f* | held out | 19 | verbatim | 34 | `DeleteQueryBuilder.andWhere` | · | · | ✓ | ✓ |
| typeorm-d043 *f* | held out | 19 | verbatim | 34 | `DeleteQueryBuilder.andWhere` | · | · | ✓ | ✓ |
| typeorm-d047 *f* | held out | 19 | renamed | 34 | `UpdateQueryBuilder.andWhere` | · | · | ✓ | ✓ |
| typeorm-d053 *f* | held out | 19 | verbatim | 34 | `SoftDeleteQueryBuilder.orWhere` | ✓ | ✓ | ✓ | ✓ |
| ionic-framework-d049 | held out | 8 | renamed | 176 | `Datetime.renderMonthPickerColumn` | ✓ | ✓ | ✓ | ✓ |
| ionic-framework-d055 | development | 14 | verbatim | 37 | `Searchbar.emitValueChange` | ✓ | ✓ | ✓ | ✓ |
| ionic-framework-d056 | development | 14 | verbatim | 37 | `Searchbar.emitValueChange` | ✓ | ✓ | ✓ | ✓ |
| ionic-framework-d057 | held out | 15 | renamed | 30 | `Textarea.onInput` | · | · | ✓ | ✓ |
| ionic-framework-d067 *f* | held out | 23 | renamed | 37 | `RefresherContent.renderRefreshingText` | ✓ | ✓ | ✓ | ✓ |
| ionic-framework-d078 | held out | 30 | renamed | 25 | `HapticEngine.getEngine` | ✓ | · | ✓ | · |
| ionic-framework-d079 | held out | 30 | renamed | 25 | `HapticEngine.getEngine` | ✓ | · | ✓ | · |
| ionic-framework-d104 | development | 45 | renamed | 74 | `useIonViewDidEnter` | ✓ | ✓ | ✓ | ✓ |
| ionic-framework-d105 | development | 45 | renamed | 74 | `useIonViewDidEnter` | ✓ | ✓ | ✓ | ✓ |

10 donors in 8 groups; typeorm's group 19 holds 4, and the unit arm misses 4 of typeorm's 5.
Floor 30 loses only the two 25-node `getEngine` copies, as their sizes said it would.

**Cost, the context D4 reports** (per repository and arm at floor 30; floors 20 and 40 are in
`summary.json`):

| | typeorm unit / run | mikro-orm unit / run | ionic-framework unit / run | hono unit / run |
|---|---|---|---|---|
| Patches | 91 | 111 | 112 | 777 |
| Pairs a patch: mean | 0.110 / 0.242 | 0.081 / 0.063 | 0.071 / 0.089 | 0.140 / 0.219 |
| 95th percentile / max | 1 / 1, 1 / 3 | 1 / 1, 1 / 1 | 1 / 1, 1 / 1 | 1 / 2, 2 / 3 |
| Mirror pairs a patch | 0 / 0 | — | — | 0.019 / 0.033 |
| Verbatim pairs (of all) | 1 / 18 | 4 / 4 | 4 / 5 | 109 / 170 |
| Control hits | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| Pairs against `excluded` ids (all patches) | 0 / 4 | 1 / 1 | 0 / 4 | 0 / 0 |
| Largest bucket a pair came from | 2 / 11 | — / 3 | 3 / 2 | 2 / 2 |

- **Hono, beside hash match.** run@20 costs 0.263 pairs a patch on hono (run@30 0.219), under
  hash match's bar of 0.5. The figures do not compare one for one, and the difference is
  worth knowing (found when reading the outputs after the run): all 204 of hono's run@20 pairs
  come from the 205 control patches, and 200 of them pair the control's copy with its own
  donor (a `fragments-v1` control plants another hono block verbatim). Its 572 plant patches
  give no other pair at all, against hash match's 243 other pairs for run4@20 on the same
  plant patches, counted before merging, 176 of them the mirror: one pair per bucket takes
  the original over its mirrored and other copies. So hono's cost from collisions is about 4
  pairs in 777 patches.
- **Plant against control patches** on the cost targets, at floor 30, pairs unit / run:
  typeorm 10 / 17 from plants and 0 / 5 from controls, mikro-orm 7 / 6 and 2 / 1,
  ionic-framework 7 / 7 and 1 / 3. `fragments-real-v1`'s controls re-add real code chosen
  to have no 4-statement run equal to one elsewhere in the harvest's scope, so they are a
  weak test of cost; most of the cost comes from the plant patches.
- **Total caps** (D11): a cap of 3 pairs a diff function changes only typeorm's run arm
  (0.253 → 0.231 at 20, 0.242 → 0.231 at 30); caps of 5 and 10 change nothing. No cap cuts a
  right pair anywhere.
- **The cap's pick.** Computed after the run from each right pair's `match` against the
  case's original: at run@30 the pick is the original in 28 of 39 reached typeorm cases, 32 of
  36 mikro-orm and 37 of 42 ionic-framework; in the rest it is another member of the same
  bucket. Of the 12 worth copies reached at run@30, 10 get the original and 2 (typeorm-d047,
  -d053) `DeleteQueryBuilder.andWhere`, another copy in their group.
- **The control hit** is typeorm-e000's control at run@20 and run@30: a 35-node run at
  `RdbmsSchemaBuilder.ts:675-680` against the original's lines `266-271` in the same file.
- **Mirrors.** No pair from a typeorm patch touches the driver or codemod trees at any arm or
  floor; mikro-orm and ionic-framework have no tree marked.

**Each repository's own functions read as if newly added** (floor 30; functions with a span
in the arm, mean other functions reached, those with any, 95th percentile / max; buckets of 2
or more functions over the index, and the largest):

| | unit | run |
|---|---|---|
| typeorm | 2,931; 0.203; 497; 1 / 5; 310 buckets, largest 12 | 1,303; 0.738; 534; 3 / 9; 1,008 buckets, largest 41 |
| mikro-orm | 3,752; 0.024; 87; 0 / 2; 63, largest 4 | 1,508; 0.089; 113; 1 / 3; 146, largest 8 |
| ionic-framework | 3,169; 0.040; 126; 0 / 1; 64, largest 5 | 1,359; 0.060; 80; 1 / 2; 64, largest 4 |
| hono | 988; 0.111; 110; 1 / 1; 75, largest 6 | 400; 0.115; 46; 1 / 1; 108, largest 2 |

typeorm's own code, with its driver mirror and query builders, is the costly reading: a
function of it read as new pairs with 0.738 others by run at floor 30, up to 9, from buckets
of up to 41 functions. The plant and control patches do not reach that code, so the cost bar
does not see it; a diff that edits a mirrored driver would.

**What `named_nodes` leaves out** (H25): no unit has statements but no named node. Functions
with no statement at all, which no floor can admit: typeorm 57 of 2,988, mikro-orm 31 of 3,783,
ionic-framework 30 of 3,199, hono 10 of 998 (blocks 11, 10, 4, 14). The signature and braces
are about a third of a function's tokens (mean share outside its statements 0.356, 0.391,
0.322, 0.348); a unit hash covers them, its size does not count them.

## Decision

**S1 passes: the run arm at floor 30.** By the rule written before the run: the unit arm
reaches at most 9 of the 14 worth copies (floor 20; one case under the bar of 10), so it has no
floor and D1 takes runs. The run arm reaches 12 of the 14 at floor 30, with 0.242, 0.063 and
0.089 hash pairs a patch on typeorm, mikro-orm and ionic-framework, all under 1.0; floor 40
reaches 4 and fails (a). So D2's floor is 30 named nodes over runs of 4 statements, and D1's
scope is runs within units (functions and sub-blocks), as the default the user confirms at S3
with both arms side by side:

| | Unit arm (best: floor 20) | Run arm (floor 30, picked) | Run arm, floor 20 |
|---|---|---|---|
| Worth copies reached (of 14) | 9 | 12 | 14 |
| F4 drops reached (of 34) | 21 | 25 | 34 |
| Duplications reached (of 162) | 52 | 112 | 148 |
| Pairs a patch: typeorm / mikro-orm / ionic-framework | 0.132 / 0.090 / 0.098 | 0.242 / 0.063 / 0.089 | 0.253 / 0.081 / 0.116 |
| Own functions as new, typeorm (mean) | 0.327 | 0.738 | 0.937 |

The run arm's yield is by construction on this set, so what this decides is that its cost is
bearable, at about a quarter of a judge call a patch at most, and that a unit hash would miss
most of typeorm's short copies. Precision, and whether `p1` told the proof makes these copies
actionable, is S2's judged comparison.
