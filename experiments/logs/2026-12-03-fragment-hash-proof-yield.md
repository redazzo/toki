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
