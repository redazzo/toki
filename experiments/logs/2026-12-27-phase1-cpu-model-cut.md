# Phase 1: a smaller embedding model and its cut, for machines without a GPU

Can one of the two smaller local models, with a cut of its own, stand in for
Qwen3-Embedding-0.6B on a machine without a GPU? Under `v6` the first index of a repository
is the slow step there: about 14 minutes for hono on 4 cores, and toki's own not done after
69 minutes, against 2 to 5 minutes with UniXcoder or gte-modernbert (rough figures, backlog
"CI skips the tests that load a real model, and every install carries CUDA"). No cut has been measured for the smaller models: under `v6`'s 0.70
they showed 20 and 22 findings on one hono change where Qwen3 showed 6. On branch
`claude/project-thread-ahc0om`, on top of `cd1e3e0`. The Question, Arms, Dataset snapshot
and Config were written before any run; their SHA-256 at that moment is in the run folder's
`head.sha256`. Metrics and Decision were added after the runs, with one correction to the
head: the backlog entry it names was first written as "A CPU-only install", which is no
entry's name. The run folder's `head.txt` is the head as it was hashed (`sha256sum` of it
gives the value in `head.sha256`); the head was not committed before the runs, which it
should have been. The user asked for the
experiment and a recommendation; the default config does not change here.

## Question

For each smaller model: at the cut where it shows no more pairs than `v6` shows, how many of
`v6`'s hits does it keep? And how long does its first index take on a CPU?

**The reference** is `v6`'s embedding: Qwen3-Embedding-0.6B with the embedding instruction,
at cut **0.70**. It is not run again: its captures of the four rule datasets are the
[v4 cut entry](./2026-12-08-phase1-v4-cut.md)'s (`runs/2026-12-08-phase1-v4-cut/capture-*.json`,
made on a GPU in bf16). `v6` embeds as `v4` does; its later changes (Python globs, the judge's
keys) touch neither.

**Routes, hits and pairs** are the v4 cut entry's. A capture runs every case at
`embedding_threshold` 0.0 and saves each pair stage 4 hands on as `[cosine, proven, right]`.
A case is a **proof hit** when a right pair of it is proven by hash, else a **cosine-route
hit at cut c** when a right pair of it has a cosine of at least c. The **pairs left at c**
are the proven pairs and those at or over c: with no judge, each is a finding the caller
reads (before stage 8's merges), so they stand for the noise. Proof does not depend on the
model, so the rule counts cosine-route hits.

**The rule (assumed by the session, 2026-12-27; the user decides what ships), stated before
any run.** On the grid of cuts 0.00, 0.01, …, 1.00, pooled over reimpl-v1, reimpl-v2,
partial-v1 and partial-toki-v1:

1. **The matched cut** of an arm is the lowest cut at which it leaves no more pairs than
   the reference leaves at 0.70 (4,228 in the reference captures).
2. An arm **qualifies** when, at its matched cut, it has at least **95%** of the
   reference's cosine-route hits pooled (247 of 259), and at least **90%** on each dataset
   (71 of 78, 81 of 90, 46 of 51, 36 of 40).
3. If both qualify, the one with more pooled cosine-route hits is recommended; if they
   differ by 4 hits or fewer, the one whose first index of hono is faster.
4. If neither qualifies, no smaller model is recommended on this evidence, and the entry
   reports what each would cost: the pairs left at the cut where it reaches 95% of the
   reference's hits.

**Reported beside the rule, deciding nothing:** each arm's keep-every-hit cut by the v4 cut
entry's step 2 (the highest round cut, to 0.05, that clears its lowest cosine-route hit by
0.01) and the pairs left there; hits and pairs per dataset at cuts from 0.30 to 0.95; the
AUC of right unproven pairs against the rest; proof hits; and, per capture, the seconds the
first index took and the seconds the cases took, on this machine.

**Expected.** E4 found the three models' recall@5 tied and Qwen3 ahead on precision under
the judge, so I expect both arms to keep most hits at some cut, and to need a cut well above
0.70 to match the reference's pairs. Whether they then keep 95% I do not know.

**What it cannot show.**

- **Real diffs.** The four sets are planted re-implementations and planted sub-blocks. The
  pairs left on them stand in for the findings of a real change; no real commit is checked
  here, and no caller decides a finding.
- **In-sample.** The matched cut is set on the cases it is read on.
- **The reference is a GPU's.** Qwen3 on a CPU runs fp32, and its cosines may differ a
  little from these bf16 captures (drift up to 0.007 has been measured between builds).
- **Timings are rough.** One run each, on a shared cloud machine with 4 cores; the cases'
  seconds include applying each patch. Qwen3 is not timed here.
- **Other settings.** `top_k`, the floors and `hash_max_pairs` are the reference's, not
  re-tuned for either arm. Neither arm takes an instruction (neither model has a format
  for one).
- **Python.** Only partial-toki-v1 is Python.

## Arms

Two arms, each the reference's candidate config with the embedding model changed and the
instruction removed; nothing else differs.

| Arm | `embedding_model` | Instruction |
|---|---|---|
| reference (not run) | `Qwen/Qwen3-Embedding-0.6B` | `v6`'s |
| `gte` | `Alibaba-NLP/gte-modernbert-base` | none |
| `unixcoder` | `microsoft/unixcoder-base` | none |

## Dataset snapshot

hono v4.13.19 @ `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`: reimpl-v1 (118 cases),
reimpl-v2 (117), partial-v1 (100). toki `python-experiment-2026-12-07` @
`4249a2aeedba739f7cfa3b2c7c1bdb7515c94334`: partial-toki-v1 (100). The same snapshots and
cases as the reference captures; `score` refuses a capture whose dataset or cases differ.

## Config

Each arm's base is the reference's candidate (`experiments/configs/v3-instructed.toml` for
hono, `v3-toki-instructed.toml` for toki) with two keys changed:
`experiments/configs/cpu-gte.toml`, `cpu-gte-toki.toml`, `cpu-unixcoder.toml` and
`cpu-unixcoder-toki.toml`. A capture runs one at `embedding_threshold` 0.0 with `version`
`<arm config>-capture-retrieval`; its output's `config` block holds the config that ran.

```bash
E=experiments/logs/runs/2026-12-27-phase1-cpu-model-cut
for arm in gte unixcoder; do
  for d in reimpl-v1 reimpl-v2 partial-v1 partial-toki-v1; do
    uv run python -m experiments.cpu_cut capture $d --arm $arm --out $E/$arm-$d.json
  done
done
uv run python -m experiments.cpu_cut score $E/gte-*.json $E/unixcoder-*.json --out $E/score.json
```

## Metrics

Run 2026-12-27, 22:44 to 23:14 UTC, after the head above (`head.sha256`, 22:42 UTC), one
capture at a time on a cloud machine with 4 cores (Intel Xeon, 2.1 GHz), 15 GB of memory and
no GPU. Outputs in [`runs/2026-12-27-phase1-cpu-model-cut/`](./runs/2026-12-27-phase1-cpu-model-cut/):
`<arm>-<dataset>.json` (the eight captures) and `score.json`. Embedder identities:
`hf:Alibaba-NLP/gte-modernbert-base@e7f32e3c…/float32/cpu/…/first` and
`hf:microsoft/unixcoder-base@5604afdc…/float32/cpu/…/mean`. Every capture has the
reference's snapshot and cases (`score` checked), and the reference's proof hits: 39, 24, 49
and 60.

**The rule.** The reference at 0.70 leaves 4,228 pairs and has 259 cosine-route hits.

| Arm | Matched cut | Pairs left | Cosine-route hits | reimpl-v1 | reimpl-v2 | partial-v1 | partial-toki-v1 | Qualifies |
|---|---|---|---|---|---|---|---|---|
| reference | 0.70 | 4,228 | 259 | 78 | 90 | 51 | 40 | |
| `gte` | **0.75** | 3,984 | **255** (98.5%) | 77 | 87 | 51 | 40 | yes |
| `unixcoder` | **0.70** | 4,163 | **250** (96.5%) | 76 | 83 | 51 | 40 | yes |

Hits are matched case by case: an arm's hit counts as kept only when the reference hits
the same case at 0.70. Here every hit of either arm, at every cut reported, is on a case the
reference hits (`arm_only` is 0 throughout `score.json`), so the kept hits equal each arm's
own. Both qualify (at least 247 pooled; at least 71, 81, 46 and 36 by dataset). `gte` has 5 more
pooled hits than `unixcoder`, one more than the tie's 4, so the rule recommends **`gte` at
0.75** without reading the index times.

**Pairs left by dataset** at those cuts, against the reference at 0.70:

| | reimpl-v1 | reimpl-v2 | partial-v1 | partial-toki-v1 |
|---|---|---|---|---|
| reference, 0.70 | 1,271 | 1,030 | 1,366 | 561 |
| `gte`, 0.75 | 1,009 | 780 | 1,156 | 1,039 |
| `gte`, 0.80 | 684 | 505 | 780 | 566 |
| `unixcoder`, 0.70 | 1,218 | 991 | 1,337 | 617 |

The pooled match hides a difference between languages: at 0.75 `gte` leaves fewer pairs
than the reference on hono's three sets and 1.85 times as many on toki's Python set. At 0.80
it leaves fewer on hono's three sets and about as many on the Python set (566 against 561);
of the cuts reported, 0.85 is the first at which it is at or under the reference on every
set.

**Pooled, by cut** (pairs left, cosine-route hits of 259):

| Cut | `gte` | `unixcoder` |
|---|---|---|
| 0.60 | 11,778 pairs, 259 hits | 6,019, 254 |
| 0.65 | 8,822, 259 | 4,926, 253 |
| 0.70 | 6,154, 257 | 4,163, 250 |
| 0.75 | 3,984, 255 | 3,337, 243 |
| 0.80 | 2,535, 250 | 2,383, 234 |
| 0.85 | 1,769, 237 | 1,616, 217 |
| 0.90 | 1,244, 200 | 1,179, 189 |

Under `v6`'s 0.70, unchanged, `gte` leaves 1.46 times the reference's pairs, which fits the
22 findings against 6 seen before; `unixcoder` at 0.70 leaves about the reference's count
here, which does not fit its 20 against 6 on that change.

**Beside the rule.**

- The cut that still has 95% of the reference's hits (247): `gte` 0.82 (2,175 pairs, 51% of
  the reference's); `unixcoder` 0.73 (3,654 pairs, 86%).
- Keep-every-hit cut (the v4 cut's step 2): `gte` 0.65 (lowest hit 0.6895; 8,822 pairs, 2.1
  times the reference's; all 259 hits); `unixcoder` 0.35 (lowest hit 0.3848; 13,185 pairs; it
  has 257 hits at any cut).
- AUC of right unproven pairs against the other unproven ones (reimpl-v1, reimpl-v2,
  partial-v1, partial-toki-v1): reference 0.849, 0.829, 0.870, 0.919; `gte` 0.833, 0.809,
  0.872, 0.874; `unixcoder` 0.787, 0.754, 0.800, 0.890.
- Seconds for the first index (then for the cases), in the order of the datasets above:
  `gte` 128, 139, 135 and 155 (134, 127, 124 and 75); `unixcoder` 82, 84, 95 and 101 (104,
  102, 93 and 68). So hono's first index took about 2.2 minutes with `gte` and 1.4 with
  `unixcoder`, and a case about 1.2 and 0.9 seconds. toki's set is at its tag of 7 December,
  a smaller tree than today's.
- **The reference's first index, timed the same way** (added after the pull request's
  reviews, which asked for a like-for-like figure; the head says Qwen3 is not timed): the
  reference's config (`experiments/configs/v3-instructed.toml`, Qwen3-Embedding-0.6B, fp32 on
  the CPU) on reimpl-v1's index of hono, on the same machine, by `driver/time_index.py`,
  twice. The first run took **378 seconds** (`reference-index-reimpl-v1.json`, ended 23:48
  UTC), while the session edited files beside it but ran no test or other job. The second
  took **536 seconds** (`reference-index-reimpl-v1-run2.json`, 00:07 to 00:16 UTC on 28
  December), with nothing else running in the session. So the same job differed by 40%
  between two runs on this shared machine, and every timing here, the arms' included, is
  that rough. On hono `gte`'s first index (128 to 139 seconds) was about 3 to 4 times as fast
  as the reference's, and `unixcoder`'s (82 to 95) about 4 to 6.5 times. The backlog's
  earlier figure for Qwen3 on hono, about 14 minutes, is of a whole first `toki check` on a
  shared machine, not of the index alone.

**What ran.** torch `2.16.0+cu132` (the default build of a checkout, running on the CPU in
fp32, with no GPU present; the install script gives such a machine the CPU-only build, which
was not what ran here). The eight captures were made by the first version of
`cpu_cut.capture`, before the session's review; the changes since do not touch what a
capture computes (the refusal of a leftover data folder, the errors `main` catches, and
`emit` inside the `try`). `score.json` is the output of the committed `score`, run again on
those captures after the pull request's reviews made it match hits case by case and refuse
captures of mixed embedders; the counts it had before are the same. `outputs.sha256` holds
the SHA-256 of the captures, the score, the two timing outputs, the four reference captures
read, `cpu_cut.py`, `driver/time_index.py` and the four arm configs.

## Decision

**By the rule: `gte` (Alibaba-NLP/gte-modernbert-base, no instruction) at
`embedding_threshold = 0.75`** is the smaller model to recommend for a machine without a
GPU. On these four sets it shows 6% fewer pairs than `v6` and keeps 255 of `v6`'s 259
cosine-route hits, and its first index of hono took a little over 2 minutes on 4 cores,
against 6 to 9 for the reference's.
`unixcoder` at 0.70 also qualifies, with 5 fewer hits; that margin is one hit over the tie,
so the choice between the two is not a strong one. `gte`'s AUC is the closer to the
reference's on the three hono sets, and `unixcoder`'s on the Python set.

**An option the rule did not ask for: `gte` at 0.80.** It keeps 250 hits (96.5%, and at least
94% on each set, so it would also pass the rule's shares), leaves 60% of the reference's
pairs, and on the Python set shows about as many pairs as the reference (566 against 561),
where 0.75 shows 1.85 times as many. The session's
recommendation to the user is 0.75 as the rule gives it, with 0.80 named as the choice if
Python noise matters more than five hits; one Python set of planted sub-blocks is thin
evidence either way.

No config ships from this entry, and the default stays `v6`. A config for machines without
a GPU (the model, its cut, and how the install script or `toki setup` chooses it) is the
user's decision and its own change; it would cite this entry for the model and the cut.

The cut is tuned on the cases it is read on; the sets are planted, and no real change was
checked nor any finding decided by a caller; the reference is a GPU's bf16 run; the timings
are one run each. A trial on real commits (as the v6 cut entry read saved runs) is the check
this entry lacks.
