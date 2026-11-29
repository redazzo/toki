# Fragment detection: proving copies by normalised hash

Can an equal normalised hash prove a copy, with no embedding and no judge, at a size floor
that keeps out idioms? On branch `test/hash-match-measure`, on top of `52f5668`. No judge
calls and no embedding model: the measurement is deterministic.

## Question

`2026-11-24-fragment-options` arm d matched windows of 5 statements by normalised code
(stride 1) and found 56 of 60 and 154 of 165 verbatim plants with no wrong pair, but it
measured one length and no size floor, and left open what equal hashes cost across the
codebase. This entry measures that before the gate decides whether to build hash proof
(Track B's Q11; ADR-0008 rejected exact normalised matching, so building it needs a new
ADR). Everything in this section was written before any run.

**Hash.** A unit's or run's `fingerprint` from stage 2 (`prepare`): identifiers numbered by
first use within it, literals by type, comments and layout dropped, SHA-256. A run is
renumbered on its own, so a renamed copy still matches.

**Size.** The number of named syntax nodes, now counted by the parser
(`StatementNode.nodes`: named nodes wholly inside a statement's span, comments left out; a
compound statement's header counts only its header). A unit's or run's size is the sum over
its statements; a function's signature is not counted. The floors stand in for Deslop's 30
AST nodes.

**Arms.** One per kind and floor:

- **unit**: functions and sub-blocks, with F4's statement floors at 1 (the node floor
  replaces them) and `exclude_globs` kept; a diff unit matches index units.
- **run L**, L = 2 to 8: every run of L consecutive flat statements of a function, stride 1,
  a function of exactly L statements included (`statement_windows` with `whole`). Flat
  statements are `Unit.statements`, so a run can cross a block boundary. A diff run matches
  index runs of the same L.
- **Floors** 20, 30 and 50 nodes; 0 (no floor) is context only.

The diff side is the head's units and runs that overlap the patch's changed lines; the index
side is every unit and run of hono at the base, less the functions the diff replaces.

**Cases.** `partial-v1` (100 verbatim block copies), `fragments-v1` (205 verbatim plants,
each with its control) and `fragments-v2` (267 edited plants; their controls are
`fragments-v1`'s and are not run again). A pair is **right** by `runner.is_right`: the match
overlaps the original and the new side overlaps the plant. A case is **found** when the arm
gives it a right pair. A run arm can only find a plant of at least L statements, so recall
is given over the **eligible** cases (the dataset's `statements` at least L) and over all.
A control is **hit** when the control patch gives a pair whose match overlaps the plant's
original. Every other pair from a plant patch is an **other** pair: not proof of a wrong
call, since hono may hold the code twice, but a finding the agent would get.

**Collisions.** Among hono's own units and runs, per arm and floor: the equal-hash pairs
between different functions (a sub-block or run belongs to its function), and a seeded
sample of 20 of them, with their code.

**Rule.** An arm (a kind and a floor of 20, 30 or 50) qualifies when all of these hold:

1. no control is hit;
2. recall: at least 90% of `partial-v1`'s eligible cases and at least 80% of
   `fragments-v1`'s eligible cases are found;
3. cost: at most 0.5 other pairs per plant patch, the mean pooled over the three sets
   (the cap `2026-11-24-fragment-edits` set for an arm's added pairs);
4. collisions (N1): of the arm's 20 sampled hono pairs, labelled by hand after the run as a
   **copy** (code a reviewer would consolidate) or an **idiom** (boilerplate they would
   not), at least 18 are copies. To bound the labelling, only arms that pass 1–3 are
   labelled, starting from the shortest L at each floor and stopping at the first that
   passes.

The **operating point** is the qualifying run arm with the shortest L, at the lowest floor
that qualifies at that L; the unit arm is reported beside it. The outcome is "hash proof is
feasible at <operating point>", with its recall over all cases of each set and
`fragments-v2`'s recall by edit kind (the limit of exact matching), or "not feasible" when
no arm qualifies. It is a recommendation for Q11; the user decides at the gate, with S5's
window results beside it.

**Readings.**

1. A plant patch can give several right pairs; a case counts once.
2. A pair is counted once per (new, match), whatever its size; a floor drops pairs whose new
   side is under it (equal hashes give equal token sequences, so sizes agree but for
   comments and error recovery).
3. Context, not for the rule: floor 0; `fragments-v2` by edit kind for every arm; recall by
   the dataset's statement count; the collision counts at every floor.

## Arms

As in the Question, run by `experiments/hash_match.py` (`experiments/README.md`, "Hash
match") on the CPU in 52 seconds. One run; the script and the code it measures were frozen
before it and not changed after (SHA-256):

- `experiments/hash_match.py` `96533939f4c1b41f668866966916bde3c284a890ccaf085c5c2f1d5a4a88252d`
- `src/yotadiff/adapters/ts_parser.py` `7172baaca372e241b50c2494a0110ddc171bc3dca83fa49f34b68115e70f77ad`
- `src/yotadiff/model/windows.py` `c90be2e37a06aa94b8f901423347d79e859b8143c7e24f290bfca9901944a31b`

## Dataset snapshot

hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`), parsed whole at the base:
2,940 units; runs of 2 to 8 statements 4,763 down to 2,435. `partial-v1` (100 cases),
`fragments-v1` (205 cases, each with its control), `fragments-v2` (267 cases of 60 bases).

## Config

`config/v1.toml`, with F4's statement floors at 1 for hashing; the output's `config` holds it
in full. The output is 3.0 MB, so it is gzipped (121 kB):
[runs/2026-11-29-fragment-hash-match/v1.json.gz](./runs/2026-11-29-fragment-hash-match/v1.json.gz).

## Metrics

Recall over eligible cases (found / eligible), control hits, other pairs per plant patch
pooled over the three sets, and hono's equal-hash pairs between functions. Floors 20, 30 and
50; the unit arm and every run length. `n` is 100, 205 and 267 patches.

| Arm | partial-v1 | fragments-v1 | controls hit | other / patch | hono pairs |
|---|---|---|---|---|---|
| unit@20 | 90/100 (0.90) | 99/205 (0.48) | 0 | 0.107 | 174 |
| unit@30 | 64/100 | 88/205 | 0 | 0.052 | 108 |
| run2@20 | 56/100 | 158/205 (0.77) | 0 | 0.448 | 188 |
| run3@20 | 76/100 (0.76) | 190/205 (0.93) | 0 | 0.547 | 197 |
| run3@30 | 44/100 | 142/205 | 0 | 0.264 | 94 |
| **run4@20** | **61/67 (0.91)** | **156/165 (0.945)** | **0** | **0.425** | **156** |
| run4@30 | 45/67 (0.67) | 143/165 (0.87) | 0 | 0.325 | 99 |
| run5@20 | 43/47 (0.915) | 154/165 (0.93) | 0 | 0.329 | 136 |
| run5@30 | 40/47 (0.85) | 148/165 (0.90) | 0 | 0.278 | 105 |
| run6@20 | 37/40 (0.93) | 117/133 (0.88) | 0 | 0.241 | 110 |
| run6@30 | 37/40 (0.93) | 115/133 (0.86) | 0 | 0.219 | 102 |
| run7@30 | 33/36 (0.92) | 100/120 (0.83) | 0 | 0.173 | 84 |
| run8@30 | 28/30 (0.93) | 92/110 (0.84) | 0 | 0.126 | 67 |
| run4@50 | 23/67 | 81/165 | 0 | 0.138 | 31 |

Eligible-found counts only the found cases that are eligible: `partial-v1`'s `p037` (dataset
`statements` 3, five flat statements in the plant) is found by run4 and run5 but not
eligible, so those cells read 61/67 and 43/47 although the arms find 62 and 44 in all. The
dataset's `statements` and the flat statements a run sees differ for this one `partial-v1`
case and for four `fragments-v1` splits (dataset 6, at most 3 flat in either part): a
negligible effect, but a v2 should count flat statements in the planted lines.

No arm at floor 50 passes rule 2. At floor 0 (context) run2 hits one control. **Rules 1–3**
pass: run4, run5, run6, run7 and run8 at 20; run6, run7 and run8 at 30. run3@20 fails on
`partial-v1` (0.76) and on cost (0.547); run4@30 and run5@30 on `partial-v1`.

### By hand

Rule 4's samples, labelled after the run. At floor 20 the shortest arm passing 1–3 is run4:
**20 of 20 copies** (passes; labelling at 20 stops). At floor 30 it is run6: **20 of 20
copies** (passes). No sampled pair was an idiom.

The samples are weak evidence for N1. hono keeps two copies of its adapter packages
(`adapters/<name>/src/…` and `src/adapter/<name>/…`), and 15 of run4@20's 20 pairs and 17 of
run6@30's are between those copies; across every arm and floor, 11 to 18 of each sample are.
As context, not for the rule, a throwaway script (not committed) drew a second 20 from
run4@20's pairs with the mirror left out (seed 20261129): also 20 of 20 copies (jwt/jwk
token reading, the cookie prefix, `accept.ts`'s loop twice, the css slug, `mount` against
`hono-base`, sse against stream, the jsx name checks, jws key import). Only 43 of run4@20's
156 hono pairs lie outside the mirror, and many come from the same few duplicated regions;
hono is a small, tidy codebase, so a larger one may hold idioms this sample cannot show.

The second sample's pairs, all labelled copies:

| # | size | a | b |
|---|---|---|---|
| 1 | 21 | `src/helper/cookie/index.ts:33-36` | `src/helper/cookie/index.ts:61-64` |
| 2 | 30 | `src/middleware/jwk/jwk.ts:100-103` | `src/middleware/jwt/jwt.ts:100-103` |
| 3 | 30 | `src/middleware/jwk/jwk.ts:81-84` | `src/middleware/jwt/jwt.ts:81-84` |
| 4 | 22 | `src/hono-base.ts:361-365` | `src/middleware/mount/index.ts:78-82` |
| 5 | 24 | `src/helper/cookie/index.ts:34-37` | `src/helper/cookie/index.ts:62-65` |
| 6 | 28 | `src/middleware/jwk/jwk.ts:97-101` | `src/middleware/jwt/jwt.ts:97-101` |
| 7 | 32 | `src/middleware/jwk/jwk.ts:82-85` | `src/middleware/jwt/jwt.ts:82-85` |
| 8 | 22 | `src/utils/accept.ts:50-54` | `src/utils/accept.ts:107-112` |
| 9 | 26 | `src/hono-base.ts:364-368` | `src/middleware/mount/index.ts:81-85` |
| 10 | 61 | `src/utils/jwt/jws.ts:69-75` | `src/utils/jwt/jws.ts:98-104` |
| 11 | 21 | `src/helper/css/common.ts:216-219` | `src/helper/css/common.ts:271-274` |
| 12 | 53 | `src/middleware/jwk/jwk.ts:103-114` | `src/middleware/jwt/jwt.ts:103-114` |
| 13 | 24 | `src/helper/css/common.ts:215-218` | `src/helper/css/common.ts:270-273` |
| 14 | 38 | `src/middleware/jwk/jwk.ts:114-122` | `src/middleware/jwt/jwt.ts:114-122` |
| 15 | 50 | `src/helper/streaming/sse.ts:78-87` | `src/helper/streaming/stream.ts:12-21` |
| 16 | 37 | `src/middleware/jwk/jwk.ts:126-139` | `src/middleware/jwt/jwt.ts:123-136` |
| 17 | 24 | `src/jsx/utils.ts:54-58` | `src/jsx/utils.ts:93-97` |
| 18 | 28 | `src/middleware/jwk/jwk.ts:99-102` | `src/middleware/jwt/jwt.ts:99-102` |
| 19 | 24 | `src/utils/accept.ts:49-53` | `src/utils/accept.ts:106-111` |
| 20 | 34 | `src/middleware/jwk/jwk.ts:83-86` | `src/middleware/jwt/jwt.ts:83-86` |

Rule 4's own samples (run4@20, run6@30) are in the output's `collisions`; every pair in both
was labelled a copy. **Few independent cases.** The 156 hono pairs at run4@20 come from 36
function pairs; the 43 outside the mirror from 12, 18 of those pairs from jwk/jwt alone.
Labelled whole, after the PR #31 review: 8 copies (jwk/jwt, `mount`/`hono-base`, css
`cssCommon`/`keyframesCommon`, `getCookie`/`getSignedCookie`, jws key import, jsx name
checks, `accept.ts`, sse/stream) and 4 borderline (`timing.ts`'s `setMetric`, `startTime` and
`endTime` pairwise, which share only a "Metrics not initialized" guard clause; `useCallback`
against `useMemo`, the hook-stash prologue).

### Context

- **The operating point's recall over all cases**: `partial-v1` 62/100, `fragments-v1`
  156/205 (none of the 40 three-statement plants, 76 of 84 at 5–9, 80 of 81 at 10+),
  `fragments-v2` 157/267. With the unit arm at 20 as well: `partial-v1` 90/100,
  `fragments-v1` 157/205.
- **`fragments-v2` at run4@20, by edit**: literal 45/47, rename 44/51, delete 27/60, insert
  22/58, rename then insert 19/51. Normalisation absorbs renames and literal changes; an
  inserted or deleted statement breaks every run across it. run3@20 holds up better (insert
  52/58, delete 47/60) but fails rule 2 and 3.
- **Runs miss code in callbacks.** Runs come from a function unit's flat statements, and a
  callback that is not a unit (`xs.forEach((x) => { … })`) is one flat statement, so its body
  has no runs. 11 `partial-v1` plants copy such a block: no run arm finds them, the unit arm
  (sub-blocks are found inside callbacks) finds all 11. Runs of sub-blocks would close this.
- **Other pairs** are equal-hash matches the agent would get beside the right one. The output
  keeps no match location. The PR #31 review re-ran the script keeping them: of run4@20's 243
  other pairs, 176 match the mirrored copy of the original's file, 31 elsewhere in the
  original's file and 36 other files, about 0.12 a patch without the mirror. They are
  skewed: 515 of 572 patches have none, 57 carry all 243 (up to 17), partly because
  overlapping stride-1 runs over one duplicated region each count. The cost counts pairs
  before merging, not findings.
- **Rule 1 says little for exact hashing.** A control plants another donor in the same place;
  to hit, its code would have to hash equal to the plant's original, which the dataset's
  construction makes unlikely. 142 of 205 control patches do give run4@20 pairs, against
  other code. The control was built for embedding search, where it tests something.

## Decision

**Hash proof is feasible at run4@20**: runs of 4 flat statements, stride 1, with at least 20
named nodes. It finds 91% of `partial-v1`'s eligible plants (61/67, one case above the
bar) and 94.5% of `fragments-v1`'s, hits no control, costs 0.425 other pairs a patch, and
every sampled hono collision was a copy.
The unit arm at 20 beside it adds the copies inside callbacks (`partial-v1` 62 → 90 of 100).

This is a recommendation for Q11 at the gate, where the user decides with S5's window results
beside it. Before relying on it there: the collision evidence is mostly hono's mirrored
adapters and 12 independent function pairs (4 borderline), so the gate should first count
collisions on a second, larger and less tidy repository; rule 1 tests little for exact
matching; the edited copies show exact matching's limit (an insert or delete loses about
half); and building it needs a new ADR reversing part of ADR-0008.

**Corrected before merge** (PR #31 review): the run4@20 and run5@20 `partial-v1` cells and the
Decision's recall (they had counted `p037`, found but not eligible; the rule always read the
eligible-found 0.910 and 0.915, so no outcome changes); the eligibility note, the second
sample's pairs, the whole-set labels and the readings on cost and rule 1 were added. The run,
its output and the hashed files are unchanged.
