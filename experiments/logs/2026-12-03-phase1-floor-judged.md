# Phase 1: the judge on what F4's statement floor at 4 adds

Does the judge call the copies that floor 4 newly finds actionable, without calling the other
pairs floor 4 adds actionable when they are not worth acting on? It judges what
[the floor search](./2026-12-03-phase1-floor-search.md) added at `min_statements` 4 to v1's
pairs at 5, on [fragments-real-v1](./2026-12-02-fragment-real-set.md) and on the diff side. On
branch `test/small-functions`, uncommitted, on top of `a4b6745`. That run's rule stopped on
ionic-framework's index-side cost, and the user chose to go on so that this run's harm test
decides on N1 (its Decision). This run changes no setting.

## Question

Written before any judge call. A count run with no call (`experiments/floor_judged.py`
without a flag) came first, to fix the sample sizes from the floor search's cost figures; it
collected the same pairs the floor search logged, patch by patch and function by function.

**Pairs.** From the floor search's *floor4* index of each synthetic base: per `duplication`
case, the function pairs its plant and control patches hand on under *floor4* and did not under
*floor5* (452 over the 272 patches, 162 plant and 110 control, as the floor search counted); and, on the diff side, the
function pairs each function floor 4 newly admits hands on when searched as a diff that
touches it would search it (642 functions, 4187 pairs). One unit pair stands for each function
pair: the case's right pair with the best cosine when the function pair holds one, else the
pair with the best cosine. Pairs go to the judge as search hands them on: no suppression, no
verdict cache, no merge.

**Labels.** A right pair on a plant patch keeps the set's label (worth acting on or not). Every
other judged pair is labelled blind, from its two units' code alone, by the session's own
reading (the same question as the set's labels: would a reviewer ask for the copy to be
consolidated?). Only pairs the harm reading calls actionable need a label, so the labelling
sheet holds those shuffled among at least as many judged pairs that are not (at least 20),
drawn by seed, with no verdict, score or set name in view; the run prints no verdict while it
judges.

**Rule (the small-functions effort's D4).** `p1`, config v1's judge settings, 3 calls a pair,
majority:

- **(a) Benefit.** Of the 14 cases floor 4 newly finds that are labelled worth (10 held out,
  4 development), at least half get an actionable verdict (`reuse_existing`,
  `extract_shared`, `consolidate_cluster`) on a right pair by majority. 14 cases give only a
  coarse reading; the Wilson interval is given.
- **(b) Harm on the set's patches.** At most 5% of the drawn held-out plant and control
  patches of the `duplication` cases have an added pair judged actionable and labelled not
  worth.
- **(c) Harm on the diff side.** At most 5% of the drawn newly admitted functions have a
  pair judged actionable and labelled not worth.

All three hold: the judged run passes. Any fails: the Decision is left for the user.

**Readings.**

1. A call with no answer (an error, refusal, timeout) is asked again, 3 tries in all. A pair
   still short of answers counts each missing answer as actionable for harm (a pair so
   counted needs a label), and as not actionable for benefit.
2. (b) counts every drawn patch, with added pairs or not; (c) every drawn function, with pairs
   or not. Both are pooled over the three repositories, and reported by repository.
3. Reported, not ruled on: high-confidence counts; the development part of (a); by repository;
   pairs judged actionable in all. The judge's reasons are read by hand on the development
   part only (the 4 development cases of (a)), so the held-out part stays usable for a later
   prompt. Development patches and the not-worth cases' development right pairs are not
   judged.

**Sample sizes**, fixed from the floor search's cost figures (held-out patches: 1.74 added
pairs a patch; newly admitted functions: 5.1 to 7.6 pairs each) and the count run, under about
900 calls with room for retries: (a) all 14 cases, one right pair each (`items.json` holds 17 right pairs labelled worth; the other 3 belong to cases floor 5 already finds and are not judged); (b) 70 of the 182 held-out
patches, drawn by seed `20261204` from all three repositories together; (c) 7 newly admitted
functions per repository (21), drawn by the same seed. That is 286 pairs and 858 planned
calls (patches 156 pairs, diff side 130). A larger (b) or (c) passes the cap.

**Cap.** 900 attempts, a retry or an attempt a stopped run left unfinished included. A usage
limit stops the run, and it goes on from `calls.json`. 4 calls run at once.

## Dataset snapshot

fragments-real-v1, every file checked against its `manifest.json`
(SHA-256 `bee5ff5d12bed711c5f765ef0bef3b5c515ae75d50828b9e958dbbc6aa75d2cf`) as the floor
search checks it; `dataset.json` SHA-256: typeorm
`61631f6d8e9111c4fb75d7726763bab675fd209e3cc3bb56dd911479b43a8f66`, mikro-orm
`6d30029bce723afc5496a6accdbf24361ccf4d7ba7daa48ab5aa5e202facf7cc`, ionic-framework
`4f23fea393b7e4bd383bbf444e10c7551b538e14f41cfd0e61f2cc53e1fa7799`. The floor search's outputs
in [runs/2026-12-03-phase1-floor-search/](./runs/2026-12-03-phase1-floor-search/).

## Config

Search: `config/v1.toml` as `floor_search.arm_config` makes *floor4*
(`v1-retrieval-floor4`: `min_statements` 4, `top_k` 10, `embedding_threshold` 0.65). Judge:
config v1's `claude-sonnet-5-5`, effort `medium`, `p1`, the CLI judge (ADR-0007), no internal
retry. All three targets are public (ADR-0014).

## Arms

One: the pairs floor 4 adds, judged by `p1` through `experiments/floor_judged.py`
(`experiments/README.md`, "Floor judged").

## Metrics

Run of 2026-12-03, 07:35–07:55 NZDT, on the RTX 3050 Laptop (collection) and the CLI judge;
`experiments/floor_judged.py` SHA-256
`27e61b22af5c53355ef29cb74765f16f013862937b8857c0cca0c94132d008cf`, unchanged from the count
run to the summary. The manifest check passed; every patch and every newly admitted function
gave the floor search's function pairs. 858 calls, 0 failed, none asked twice, no usage limit.
Outputs in [runs/2026-12-03-phase1-floor-judged/](./runs/2026-12-03-phase1-floor-judged/):
`items.json` (the 4639 added pairs), `sample.json`, `calls.json` (every call; SHA-256
`8b95ef7de3943e518428fee1d1d51ad8702fb4a1b3f31bcfd8548242efaed1e3`), `sheet.json` and
`labels.json` (the blind labels), `summary.json` (SHA-256
`46722c908cc431a353625657afc6b471770d4d72e0c7888398f3bbd73fe035f0`).

**The rule.** It fails, on part (a) alone:

| Part | Bar | Reading | Wilson 95% | Holds |
|---|---|---|---|---|
| (a) Benefit | ≥ 50% of 14 | **2 of 14 (0.143)** | 0.040–0.399 | **no** |
| (b) Harm, held-out patches | ≤ 5% | 1 of 70 (0.014) | 0.003–0.077 | yes |
| (c) Harm, diff side | ≤ 5% | 0 of 21 (0.000) | 0.000–0.155 | yes |

(a) fails beyond doubt: the whole interval lies under the bar, and 5 more cases would be needed.
The two found are typeorm-d053 (2 of 3 `extract_shared`) and ionic-framework-d049 (3 of 3);
none is found at high confidence. The other 12 right pairs got `intentional` on all 3 calls,
at medium confidence: typeorm-d013, -d042, -d043, -d047; ionic-framework-d057, -d067, -d078,
-d079 (held out) and -d055, -d056, -d104, -d105 (development). Held out alone: 2 of 10.

(b)'s one harmed patch is ionic-framework-d096's plant: its right pair, labelled not worth by
the set (`createOverlayComponent`'s `Overlay` constructor against the `react-component-lib`
copy, cosine 0.9998), got `reuse_existing` on all 3 calls. By repository: ionic-framework 1 of
29, mikro-orm 0 of 20, typeorm 0 of 21. 41 of the 70 drawn patches had an added pair. (c): all
21 drawn functions had pairs (130 in all); none was judged actionable. That holds by
construction, not by chance: `draw` takes its pool from the items, so only a function with at
least one pair can be drawn, 582 of the 642 (60 have none: typeorm 14, mikro-orm 26,
ionic-framework 20). (c) was so measured over functions with pairs, not every newly admitted
function as reading 2 says; that leans its harm share up, not down, so its pass stands (found
in the PR #40 review). Wilson upper bounds by
repository, with 7 functions each, are 0.354.

**Verdicts.** Of 286 judged pairs, 3 are actionable by majority (the 2 benefit pairs and
d096's); 84 are `intentional` by majority. Calls: patch pairs `not_similar` 286,
`intentional` 174, `extract_shared` 5, `reuse_existing` 3; diff-side pairs `not_similar` 319,
`intentional` 71, none actionable. Confidence: high 704, medium 154.

**Labels.** Since only 3 pairs were judged actionable and all 3 carry the set's label, no pair
needed a blind label. The sheet held the 20 decoys `DECOYS` sets as its floor, drawn by seed
from the 266 judged pairs with no set label, and they were labelled as the Question says, by
the session reading only each pair's code, file, symbol and lines, before reading any
verdict: all 20 not worth (15 `idiom`, 5 `mirror`: generated Angular proxy constructors,
per-driver overrides, callers and callees). A blind labeller could tell from the sheet's size
alone that no pair needed a label, so the blinding was moot here. The sheet was not fully
blind either: each pair's heading was its item id, which names the case and whether the pair
came from a plant patch, a control patch or the diff side (found in the PR #40 review). No
label fed a ruling, so the outcome is unchanged; `docs/backlog.md` records the fix.

**Reasons, development part only** (read by hand; the held-out reasons were not read). All 12
development calls on the 4 development right pairs say `intentional`, each saying the two
units are identical or differ only in the context method they call, and then that the code is
small: "the 8 lines of code are not enough to justify coupling the two" (d055), "a shared
helper would save very little code" (d056), "thin boilerplate" in a "hook family" (d104,
d105). They are `emitValueChange` copied across Stencil components and Ionic's React lifecycle
hooks: the judge treats a copy this short, in a framework's per-component pattern, as
deliberate. This is the same `p1` behaviour the backlog records for short guard copies.

## Decision

**Floor 4 is not adopted; `min_statements` stays 5.** Decided by the user, 2026-12-03, on the
figures above. The rule fails on (a): `p1` calls 12 of the 14 newly found copies labelled worth
`intentional`, so a lower floor alone hands on copies the judge then sets aside. Harm is low
((b) 1 of 70, (c) 0 of 21), so the floor costs little, but it delivers almost nothing while
the judge decides short copies as it does. No setting changes; `config/v1.toml` is unchanged.

The two gates agree with each other and not with the labels: F4 drops functions under about 5
statements, and `p1` asks for "real and substantial" logic, calling a short copy too small to
share. Of the 12 set aside, 6 were read in the user's audit and 4 of those flipped to worth.
Size is related to worth but does not decide it: the share labelled worth rises with size in both forms, yet small verbatim copies are mostly worth acting on and large renamed ones nearly all are. The label kinds (`copy` for all 95 worth, `idiom` or `mirror` for all 67 not) were written by the same labeller in the same act, so they give the reason for each label (same content against same shape), not independent evidence. On short copies the labels are also least settled: 4 of the 12 `p1` set aside were first labelled not worth and flipped in the audit, and with 14 cases found in-sample, "`p1` is wrong about short copies" is likely rather than settled. The next step is the backlog's "Prove copies by normalised hash before the
judge": find copies below the floor by equal normalised hash and tell the judge what the hash
proved, so that size alone is no reason for `intentional` on a proven copy; `not_similar`
stays. That needs a spec change and an ADR first.
