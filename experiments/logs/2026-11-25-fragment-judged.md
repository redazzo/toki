# Fragment detection: the judge on the pairs that windows add

Does the judge find the copied fragments that windows put forward, without new false reports? On
branch `feat/fragment-detection`, on top of `7b8ff19`.

## Question

The spec's A8, by D26. Written before any judge call. The count run (no calls) came before the final sampling rule.

**Pairs.** The function pairs windows add to v1's (v1 has no function pair of them: D22), by the built
path, on: the plants of the 60 D8 (ii) cases (fragments-v2's bases); reimpl-v1, reimpl-v2 and
partial-v1; and, reported only, the 205 fragments-v1 controls.

**Rule (D26).** `p1`, 3 calls a pair. **Pass** if (a) at least 50% of the 60 plants get an actionable
high-confidence verdict on the right pair; (b) over the three sets, wrong added pairs turned actionable
are at most 5% of the patches run; (c) the mean real added pairs a patch there is at most 1.0.

**Readings.** Where two fit, the stricter is taken.

1. A call *hits* if its pair is right (`is_right`), its verdict is `reuse_existing` or `extract_shared`,
   its confidence is high, its ranges pass stage 7's check, and one of them overlaps the copy and the
   original. That range test narrows `is_right`'s looseness (F6); a range over both whole functions
   still passes it. No control needs excluding: A7's run excluded none.
2. A pair is a hit if 2 of its 3 calls are. A plant is found if a pair of it is. The 60 stay the
   denominator: a plant whose right pair v1 had, or windows did not add, or no call judged, is missed.
3. A call is *wrong* if it is actionable, at any confidence, and the pair is not right or no range
   lies on both copies. A pair is wrong if 2 of 3 calls are; (b) counts pairs, pooled over the three
   sets, over every patch run, also those without an added pair. Wrong pairs carry no hand label.
4. A failed call (an error, refusal, timeout or wrong model) is asked again, 3 tries in all, and is
   never a verdict. A call still unanswered is no hit in (a) and a wrong call in (b).
5. Over 190 pairs, 190 are judged (570 calls, 30 left for retries): every right pair of the plants,
   the only ones that can hit; the three sets share the rest equally, by seed 20261121, a set with
   fewer giving up its rest; the controls get what is left. D26 said to sample evenly: the user
   chose this after seeing the pair counts, before any call (D30). (b) is scaled up by set; a set
   with pairs but none judged counts them all as wrong; in (a) an unjudged plant is missed. (c)
   always counts every pair. The plants' and controls' wrong counts are not decisive, and the
   plants' is over their right pairs only.
6. Pairs go to the judge as search hands them on: no suppression, no verdict cache, no F9 merge.

**Cap.** 600 attempts, a retry or a call a stopped run left unfinished included. A usage limit stops
the run; it goes on from `calls.json`. 4 calls run at once.

**Dataset snapshot.** hono `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`; sha256 of `dataset.json`:
fragments-v1 `996230dc54beccf66be2dbaf2bc8cdb1097a6c7742bcdcd0be3d5eb4e545b44e`, fragments-v2
`d809442bdd8dd7c123f9300649d312cfd25724fc0775291c42c52e66bc53b210`, reimpl-v1
`dd155f0719ead54221053cd7106a9cc51747c7f090db622a5a73ff908f7cddd6`, reimpl-v2
`e6827876d70a133b23c2fe3515ef345d2734e45e96bc3c165d9ca2685649bd97`, partial-v1
`769ea9aeda6e59347d714a564c7bcefb8820445e90546cc541dedde94c7e1c71`.

**Config.** `config/v1.toml` with `windows_enabled = true` and `window_threshold = 0.75`, version
`v1-fragment-judged`: `claude-sonnet-5-5`, effort `medium`, `p1`, CLI judge, no internal retry.

## Arms

One: the pairs windows add, judged by `p1`, through `experiments/fragment_judged.py`
(`experiments/README.md`, "Fragment judged"). The script was frozen (hashed) before the run and is
unchanged. 570 calls, 0 failed, none asked twice. Output: `pairs.json`, `calls.json` (every call) and
`summary.json` in [runs/2026-11-25-fragment-judged/](./runs/2026-11-25-fragment-judged/).

## Metrics

Judged of the added pairs: plants 47 of 74 (all 47 right pairs), reimpl-v1 31 of 31, reimpl-v2 29 of 29,
partial-v1 83 of 102, controls 0 of 220. Recomputed from `calls.json` without the script: same.

| Part | Limit | Result | Holds |
|---|---|---|---|
| (a) plants found | at least 30 of 60 | **0** of 60 | no |
| (b) wrong pairs turned actionable, over 335 patches | at most 5% | 6 pairs, 1.8% | yes |
| (c) mean added pairs a patch | at most 1.0 | 0.484 (162 of 335) | yes |

The controls, reported only, add 1.073 pairs a patch (220 of 205 patches); none was judged.

- Plants, 47 pairs, 141 calls: 117 `not_similar`, 24 actionable, all of them at `medium`
  confidence, none at `high`. By majority 7 pairs are actionable at any confidence (`run` 2 of 28,
  `partial_block` 1 of 6, `inline` 4 of 13); 38 pairs got the same verdict 3 times. 14 plants have no
  right added pair; v1 already has a right pair of some level on 10 of the 60.
- (b)'s 6: reimpl-v1 r006, r031, r097 and reimpl-v2 r001, r006, r095. Read by hand from the reasons, not
  labelled: all six describe real shared logic (a search-params loop, `replaceGroupMarks`,
  `isOldBunVersion`), so some or all may be duplicates the ground truth does not list.
- partial-v1: of 56 right pairs judged, 10 are actionable by majority, 1 at `high`; none of 27 wrong
  ones are. All 570 calls: 11 actionable at `high`.

## Decision

**The rule fails on (a). No config turns windows on; `windows_enabled` stays false in every config.**

**Reading of the failure, made after the verdicts; it changes no outcome.** The judge mostly sees the
copied lines and dismisses them. In the reasons read by hand (14 first calls), it names the lines and
calls them stray, pasted by mistake or unused. A loose word search made afterwards over `reasoning` (the
words `stray|past(e|ed|ing)|artifact|leftover|by mistake|accident|erroneous|misplaced|undefined|leaked|bug`;
no hand check) matches most of the 141 plant calls (136; other word lists give 129 to 136). The plants are
statements copied into a function chosen without regard to meaning. Many refer to variables that do not
exist there; others are unused or make code unreachable. So the judge has a point: such code is better
deleted than shared. So this run does not tell a judge that
cannot use windows from a test set that does not resemble a real copied fragment, and it cannot say how
windows do on real ones. Search is not the cause for most plants: 46 have a right added pair and v1 has a
right pair on 10 others, so 56 of 60 are found by one or the other; f076, f077, f083 and f088 by neither.

**Not to be read from this.** (a) asks for `high` confidence, which phase 0 found rare (backlog, "High-confidence
verdicts are rare"; here 11 of 78 actionable calls); dropping that would still leave 7 of 60. No plant was
chosen to fit its host, so re-tuning the prompt on it would fit the artefact. A further
attempt needs a set with plants that fit their host, and held-out ones, before any prompt change.
(a) counted an unjudged or unadded plant as missed, the stricter reading; at most 46 could have been found.
