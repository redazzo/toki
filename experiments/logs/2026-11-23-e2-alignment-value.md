# E2: alignment value

Experiment E2 of the spec ("Evaluation and rollout"): whether stage 6 (Smith-Waterman over
statement-node vectors) is enabled at phase 1. Run on 2026-11-23 from branch
`feat/e2-alignment-value`, on top of `2b89ef0` (main after PR #12). Same machine as E4, E1
and E3 (RTX 3050 Laptop, 4 GB): Qwen3-Embedding-0.6B on the GPU in bf16; the judge is
`claude-sonnet-5-5` through the `claude` CLI.

## Question

Does adding the alignment rerank improve precision or localisation? The rule, from the spec,
written before the run: **enable alignment if (b) improves precision or localisation on the
re-implementation test or the partial-clone set. Otherwise leave it disabled and re-test in
phase 2 against logged live pairs.**

Method (D38). Stage 6 does not filter what reaches the judge: it adds an alignment score and
matched ranges to each pair, and the delivery rule applies `alignment_threshold`. With
alignment on, the judge is told ranges are not needed, and a finding's ranges are stage 6's,
so stage 8's range checks and its F9 merge (the widest pair of a group gives the finding)
work on stage 6's ranges. Each arm is run once, judged, and the score cut is swept from the flags it kept
(`experiments/e2_compare.py`; `experiments/README.md`, "E2 comparison"): precision is
compared at equal recall, with arm (a) cut on the embedding cosine and arm (b) on the
alignment score, and localisation over the right flags of each run as made.

## Arms

| Arm | Config | Stage 6 | Ranges come from |
|-----|--------|---------|------------------|
| (a) | `experiments/configs/e1-original-none.toml` (E1's choice, D32) | off | the judge |
| (b) | `experiments/configs/e2-aligned.toml` | on: no transform, τ 0.7, `gap_open` 1.0, `gap_extend` 0.5 (E3, D36); `alignment_threshold` 0, so every flag keeps its score | stage 6 |

Nothing else differs: Qwen3-Embedding-0.6B, representation original, transform none, `top_k`
10 at both levels, judge prompt `p1`.

## Dataset snapshot

As E1 and E3: hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`);
`experiments/datasets/reimpl-v1/dataset.json` (118 cases), `reimpl-v2` (117), `partial-v1`
(100), each on `--sample 30 --seed 20261121` (the S13b, E4 and E1 case ids for the
re-implementation sets). As in the baseline and E4, the re-implementation sets are not fully
blind, so their recall is likely optimistic, and 30 cases give wide intervals.

## Config

Each run's full config is the `config` key of its output. Arm (b):
[runs/2026-11-23-e2-alignment-value/](./runs/2026-11-23-e2-alignment-value/)
`aligned-<dataset>.json` (`version` `e2-aligned`). Arm (a): `original-none-partial-v1.json`
in the same folder, made the same day; on the re-implementation sets arm (a) is E1's judged
runs, `runs/2026-11-22-e1-representation/original-none-judged-reimpl-v<N>.json` (`version`
`e1-original-none`), made on 2026-11-22 and not repeated. The package code is the same for
all of them (S17 changed only `experiments/`). `compare.json` is `e2_compare`'s output over
the three sets. `verdicts.json` holds, for every pair search handed the judge in the 90
cases, the verdict each arm's judge gave it. `cases.json` holds, for each case, whether
each arm hit, and for a case only arm (a) hit, where arm (b) lost it. Both are made by
`experiments/e2_verdicts.py` (`experiments/README.md`, "E2 comparison") from the runs'
verdict caches and arm (b)'s outcome events, which are not committed. Re-run on those
caches, it reproduces `verdicts.json` byte for byte. A pair is right by `runner.is_right`;
`a_ranges` says whether arm (a)'s judge gave matched ranges.

Each arm ran with its own data directory and an empty verdict cache. No case failed open.

## Metrics

**As run**, no cut. Hits are cases with a right flag, of 30.

| Set | Arm | Hits | Flags | Right flags | Precision |
|-----|-----|------|-------|-------------|-----------|
| reimpl-v1 | (a) | 28 | 33 | 29 | 0.879 |
| reimpl-v1 | (b) | 26 | 30 | 27 | 0.900 |
| reimpl-v2 | (a) | 27 | 37 | 31 | 0.838 |
| reimpl-v2 | (b) | 22 | 32 | 26 | 0.813 |
| partial-v1 | (a) | 23 | 25 | 24 | 0.960 |
| partial-v1 | (b) | 21 | 24 | 22 | 0.917 |

Every case arm (b) hit, arm (a) hit too; nine cases were hit by (a) only (2, 5 and 2 by
set). Both arms meet the 80% precision target (D10) with no cut on every set, so recall at
the target is the hits above.

**Precision at equal recall**: the best precision a score cut reaches while keeping at
least that many hits. `b/cosine` is arm (b) cut on the cosine, to separate the score from
the run.

| Set | Hits kept | (a), cosine cut | (b), cosine cut | (b), alignment cut |
|-----|-----------|-----------------|-----------------|--------------------|
| reimpl-v1 | 26 | 0.903 | 0.929 | 0.929 |
| reimpl-v1 | 21 | 0.926 | 0.929 | 0.955 |
| reimpl-v2 | 22 | 0.885 | 0.917 | 0.852 |
| reimpl-v2 | 20 | 0.885 | 0.917 | 0.952 |
| reimpl-v2 | 18 | 0.900 | 0.917 | 1.000 |
| partial-v1 | 21 | 1.000 | 1.000 | 1.000 |

Each cell differs from its neighbours by one to three flags out of about 30. On reimpl-v1
arm (b) leads by one flag at its full recall. On reimpl-v2 the alignment cut is behind both
cosine cuts at arm (b)'s full recall (22 hits) and ahead only after giving up two to four
more hits, by which point arm (b) is seven to nine hits behind arm (a) as run. On partial-v1
there is nothing to gain: every arm reaches precision 1.0 at 21 hits.

**Localisation**, over right flags as run: the mean share of the ground truth's lines the
flag's matched ranges cover (line recall). Line precision is 1.0 in every cell but two
(0.94 and 0.997, arm (b)), because a range is confined to a unit that lies inside the ground
truth, so it does not separate the arms.

| Set | Arm | Match side, vs `original` | New side, vs `planted` |
|-----|-----|---------------------------|------------------------|
| reimpl-v1 | (a) | 0.902 | 0.825 |
| reimpl-v1 | (b) | 0.672 | 0.582 |
| reimpl-v2 | (a) | 0.919 | 0.896 |
| reimpl-v2 | (b) | 0.694 | 0.560 |
| partial-v1 | (a) | 1.000 | 1.000 |
| partial-v1 | (b) | 0.773 | 0.818 |

The judge's own ranges cover more of the duplicate than stage 6's on every set. Some of the
gap is by construction (stage 6's ranges never take in a signature line or closing brace),
but on partial-v1 the ground truth is a sub-block and the judge's ranges cover all of it on
all 24 right flags.

**Why arm (b) loses hits: the judge's prompt and stage 8 on stage 6's ranges, not the
alignment score.** The nine cases only arm (a) hit were lost in two places (`cases.json`):

| Set | Lost at the judge | Lost at the F9 merge |
|-----|-------------------|----------------------|
| reimpl-v1 | `r035` | `r097` |
| reimpl-v2 | `r046`, `r055` | `r010`, `r023`, `r088` |
| partial-v1 | `p097` | `p053` |

*At the judge* (4 cases): arm (b)'s judge called no right pair of the case actionable.
*At the merge* (5 cases): arm (b)'s judge called a right pair actionable (in `r097` and
`r023` the very function pair arm (a) flagged, with the same `reuse_existing`), and stage 8
logged no event of its own for that pair. It was merged (F9) into a group whose widest pair
by stage 6's ranges had an `intentional` verdict, so the finding was logged with `failed:
verdict` and was no flag. In each of the five, the logged finding's id is that `intentional`
pair's. Stage 8's range checks lost none: no right pair arm (b)'s judge called actionable in
these cases was dropped as `ranges_missing` or `outside_changed_lines`. In arm (a) the
widest pair is chosen by the judge's ranges, and an `intentional` judgement with no ranges
is dropped at stage 7 (`judge_ranges_missing`) before it can compete. In arm (b) every pair
competes with stage 6's ranges, whatever its verdict. One more case, `r100` (reimpl-v1), was lost by arm (b) at the merge but was not hit by
arm (a) either.

The verdict shift itself: `verdicts.json` compares the two judges' verdicts pair by pair. On
pairs that are wrong by the ground truth they agree (2,235 of 2,273 the same verdict). On
right pairs, the judge that is not asked for ranges answers `extract_shared` less often and
`intentional` more. The table counts every pair the judge was handed, including verdicts
that never became a flag (stage 7 drops an actionable judgement with no ranges in arm (a),
and the F9 merge folds several pairs into one finding), so it is many times the number of
right flags:

| Set | Right pairs | Actionable in both | (a) only | (b) only | `extract_shared` (a) → (b) |
|-----|-------------|--------------------|----------|----------|----------------------------|
| reimpl-v1 | 338 | 78 | 31 | 5 | 74 → 51 |
| reimpl-v2 | 234 | 49 | 22 | 1 | 40 → 21 |
| partial-v1 | 329 | 124 | 54 | 0 | 117 → 64 |

The shift is the same on partial-v1, where both arms ran the same day, so it is not drift
between the E1 runs and these. It is one-sided (107 pairs against 6), which the judge's
run-to-run variance does not explain. It also feeds the merge losses: of the five
`intentional` pairs that won those merges, four were actionable in arm (a)
(`extract_shared`), and one (`r010`) was `intentional` in both arms. Stage 6 itself costs about 1.1 s per case; the judge's
latency is unchanged (the same number of calls).

Seen in both arms, outside E2's question: on seven partial-v1 cases neither arm hit. In each
the copied block reached the judge (cosine 0.96 to 1.0) and the judge answered `intentional`
(five cases in arm (a), all seven in arm (b)) or `not_similar`. That is the judge's reading
of a block planted in an unrelated host, for the judge check that follows E2.

## Decision

By the rule, alignment stays **disabled** for phase 1 (`alignment_enabled = false`), to be
re-tested in phase 2 against logged live pairs (D39):

- **Precision:** no improvement beyond one flag in about 30 at equal recall, and arm (b)
  reaches fewer hits on every set. Read literally, the rule says enable on any gain, and arm
  (b) is ahead on reimpl-v1 at 26 hits (0.929 against 0.903). That gain is read as noise:
  it is one flag, and `b/cosine` reaches the same 0.929, so it does not come from the
  alignment score. The rule set no margin, and this one was chosen after the run.
- **Precision ground truth:** not built (backlog, "A precision ground truth for the
  re-implementation sets", which names E2 as a trigger). The precision comparison here turns
  on one to three flags, and a hand-labelled ground truth could move a "wrong" flag in either
  arm. It was left unbuilt, a judgement rather than something the rule settles: arm (b)
  loses hits and localisation on every set, so a gain of a flag or two in precision, at
  lower recall, would not have been taken as an improvement. The trigger stays for S18.
- **Localisation:** worse on every set. The judge's ranges already cover the planted
  sub-block exactly on the partial-clone set, the case alignment was meant for.
- **The alignment score as a cut:** no better than the embedding cosine where recall is held.

What a re-test should change: two things besides the score differed between the arms, and
each cost hits. With alignment on, the judge is not asked for ranges, and that made it call
fewer right pairs actionable (4 of the 9 lost cases). And stage 8 ran its F9 merge on stage
6's ranges, where a non-actionable pair can be the widest of its group (the other 5). A fair
re-test asks the judge for ranges in both arms, keeps the judge's ranges for stage 8's range
checks and merge, and carries stage 6's score and ranges beside them, so only the score
differs (backlog, "Ask the judge for ranges when alignment is on").

The E3 settings (D36) stay recorded for that re-test; `alignment_threshold` is not set, since
E2 did not enable the stage.
