# E4 follow-up: a task instruction for Qwen3-Embedding

Does a task instruction in front of every text Qwen3-Embedding-0.6B embeds, on the index side
and the checked side alike, separate real matches from look-alikes well enough to cut the
pairs the judge must read, without losing a hit? Retrieval only: no judge call, no API spend,
no code leaves the machine (N5). Nothing under `src/` changes; a win leads to a later change
that plumbs the instruction into `Config` and the adapter, under a new config. On branch
`feat/e4-embedding-instruction`, on top of `cf3cadc`. The Question, the Arms, the Dataset
snapshot and the Config, with the hashes of the scripts, were committed before any run
(`8f8d333`), and re-committed, still before any run, with the fixes the two rounds of review
of PR #58 asked for (the scripts' hashes and the instructed identity below are the
re-committed ones; the rule is unchanged); Metrics and Decision are added after it.

## Question

[E4](./2026-11-22-e4-embedding-model.md) chose Qwen3-Embedding-0.6B and ran every model with
no instruction; `src/toki/adapters/hf_embedder.py` feeds none, since "a code-to-code search is
symmetric". The model card says an instruction on the query side typically gains 1% to 5% on
retrieval tasks. A walk through a `toki check` run on 2026-12-07 (444 judged pairs for 12
shown findings) found a pair at cosine 0.94 that was plainly different code: the cosine
measures look, not behaviour. This entry asks whether an instruction naming the task, "same
behaviour", moves look-alikes down and real matches up.

**Why the rule is on judge load, not recall.** Retrieval recall is saturated:
[E1](./2026-11-22-e1-representation.md)'s `original-none` (v3's embedding) has recall 0.992 on
reimpl-v1 and 0.974 on reimpl-v2, every miss dropped before search; partial-v1 is 1.0. What
has room is how many pairs a cut must leave to keep every hit (the judge's load, which sets
the check's time and cost), recall@1 in the `<0.6` band, and the separation of right pairs
from the rest.

**Routes.** Hash proof is on in v3 (`hash_min_nodes` 30): a pair with a `proof` is handed to
the judge at any cosine, so a cut cannot lose it. A case is a **proof hit** when one of its
right pairs is proven, else a **cosine-route hit** when one of its right pairs is at or above
the cut. A right pair is one `runner.is_right` accepts. Every hit is reported by route.

**Pairs left.** The pairs a cut `t` leaves for the judge on a dataset: every pair search hands
the judge at `embedding_threshold` 0 that is proven or has cosine `t` or more, over all cases.
Stage 4 applies the cut after `top_k` (`src/toki/stages/search.py`), so a run at cut 0 can be
cut afterwards.

**The rule (D2, the user, 2026-12-07), stated before any run:**

- Each arm's **cut** is the highest cut, on a 0.01 grid from 0 to 1, that keeps every
  cosine-route hit on reimpl-v1, reimpl-v2, partial-v1 and partial-toki-v1 together: one cut
  per arm, as one config serves every repository. Cosines depend on the model and its input
  ([E4](./2026-11-22-e4-embedding-model.md)'s Decision), so a fixed 0.65 does not compare the
  arms.
- **The instruction wins** when, at its cut, it leaves at least 20% fewer pairs than `plain`
  at its own cut on reimpl-v1 and on reimpl-v2 each, leaves no more pairs than `plain` on
  partial-toki-v1, and loses no hit (either route) that `plain` has at cut 0. Otherwise v3
  stands.
- Reported beside the rule and outside it: recall@1 in the `<0.6` band (a case's first pair,
  proven first and then by cosine, is right), the AUC of right unproven pairs against every
  other unproven pair per dataset, and the pairs left at the highest cut that keeps 95% of
  the cosine-route hits (one hard case sets a keeps-all cut, so this shows how much the result
  leans on it).
- **The cut is tuned in-sample**, on the same cases it is read on. A win is a reason for the
  later change, which runs its own check; it is not a production setting by itself.

**One wording (D1).** Trying several wordings on these sets would fit the wording to them, so
there is one, chosen before any run.

**The private side reading (D3), outside the rule.** On yotate-video-vault, the first-use
trial's private repository, at the 30 Nov sweep's commit: each arm rebuilds the repository's
index, and reports (a) the pairs the sweep's rule would judge (in scope, at the statement
floors, in other functions, one in the other's top 10) at every cut of the grid, read at each
arm's cut; and (b) the AUC, per layer and in all, of the sweep's hand labels ("worth acting
on") over the 105 labelled unit pairs (copies 25, near-copies 24, grey band 50, inside
containers 6; 28 worth). Every labelled read is of two units; a group of three or more would
have no one cosine, and the script leaves such a group out and counts it. The reading is
weak: the labels are "worth acting on", not "is a copy", and every labelled pair was chosen
by the baseline (equal fingerprint, or v1's embedding at 0.65 or more in a top 10), so the
set holds nothing the instructed arm would surface and the baseline missed, and it favours
the baseline. It decides nothing.

**Not measured:** the instruction on the checked side only (needs a port change, and cannot
serve `toki sweep`, which has no query side); other wordings; other models; a set of "same
behaviour, different vocabulary" (the reimpl sets kept hono's vocabulary; none exists for
TypeScript or Python).

**Readings.** Fewer pairs at the same hits means fewer judge calls and a shorter check. A null
result is reported as such and recorded in the backlog narrowly: this wording, on both sides,
did not help. It says little about the instruction on the checked side only, which stays
open.

## Arms

| Arm | Embedder | Instruction |
|---|---|---|
| `plain` | v3's: `hf:Qwen/Qwen3-Embedding-0.6B@97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3/bfloat16/cuda/()('<\|endoftext\|>',)/last` | none |
| `instructed` | the same behind `experiments/instructed_embedder.py`; identity `…/last+instruct-30efc0352efa0305` | `Given a piece of code, retrieve code that implements the same behaviour` |

The format is the model card's `get_detailed_instruct`: `Instruct: {task}\nQuery:{text}`, no
space after `Query:` (the card's TEI example has one; its Python code, used here, has none).
The card was read on 2026-12-07 at the repository's top commit, `97b0c614`, the revision
toki pins. The instruction goes on every text the model embeds, index and checked code alike,
and on every piece of a unit too long for one input. Its tokens count against the model's
input limit, so a unit near it is split rather than truncated. The identity carries the
SHA-256 (first 16 hex digits) of what goes in front of a text, the instruction in its
format (`Instruct: {task}\nQuery:`), so the vector cache and the build key never mix the
arms, nor two wordings or formats.

```bash
E=experiments/logs/runs/2026-12-07-e4-embedding-instruction
H=<private home>/judged
sha256sum experiments/instruction_check.py experiments/instructed_embedder.py \
    experiments/runner.py experiments/datasets/*/dataset.json \
    src/toki/configs/v3.toml experiments/configs/v3-toki.toml \
    $H/labels.json $H/keys.json   # first: the output goes into Metrics
for arm in plain instructed; do
  for ds in reimpl-v1 reimpl-v2 partial-v1 partial-toki-v1; do
    uv run python -m experiments.instruction_check capture $ds --arm $arm --out $E/$arm-$ds.json
  done
  uv run python -m experiments.instruction_check private --repo <the private checkout> \
      --commit 4144465b0d45f76a9359ce6750fef06cafc05bff --arm $arm
done
uv run python -m experiments.instruction_check score $E/*-*.json --out $E/score.json \
    --private <private home>/instruction-plain.json \
    --private <private home>/instruction-instructed.json --repo <the private checkout>
```

The private outputs (`instruction-<arm>.json`, counts and AUCs only; the rebuilt indexes; and
`instruction-side.json`, `score`'s reading of them at each arm's cut) stay under the
repository's private home, `~/.local/share/toki/yotate-video-vault-9c719b22/experiments/`
(ADR-0014, decision 4); the script refuses a path for them inside this repository or the
target. `score.json` holds nothing from that repository. Only counts, AUCs and SHA-256 hashes
come into this entry (decision 5). `score` refuses a capture or private output whose
instruction or embedder identity is not its arm's, two arms' captures of one dataset with
different `dataset` blocks (name, version, target, commit), and
private outputs that are not one per arm of one commit, before it writes anything. The
scripts do not check the hashes; the first command above records them, and Metrics compares
them with the tables below.

Scripts, hashed before any run:

| File | SHA-256 |
|---|---|
| `experiments/instruction_check.py` | `32275a28925d9a431aafa46d862faeaec6cc8ec173a447934b356e08c69cef87` |
| `experiments/instructed_embedder.py` | `ae11ad7e3c5fb370498a7cb955e56336b748889ba9b7c11a56c084c66bdb5fa0` |
| `experiments/runner.py` | `e46234dbe921b6298aa30a6e9ea7e782462492e47d6abd5896dcd7261f08d28c` |

They run `captured_on` (`experiments/e2_verdicts.py`), `captured_run` and `auc`
(`experiments/align_grid.py`), the runner, and the sweep's `Units`, `in_scope` and
`judged_pairs` (`experiments/sweep.py`), all as at this commit. This branch also fixes the
runner's flag-all judge, which raised on a proven pair of a hash-only unit (it has no
cosine) and so failed partial-toki-v1's case `p014` open in the
[Python threshold check](./2026-12-07-phase1-python-thresholds.md): it now reads a cosine only
when there is one. A capture writes such a pair's cosine as `null`.

## Dataset snapshot

| Dataset | Version | Target | Cases | `dataset.json` SHA-256 |
|---|---|---|---|---|
| reimpl-v1 | 1 | hono `v4.13.19` `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee` | 118 | `dd155f0719ead54221053cd7106a9cc51747c7f090db622a5a73ff908f7cddd6` |
| reimpl-v2 | 2 | hono, as above | 117 | `e6827876d70a133b23c2fe3515ef345d2734e45e96bc3c165d9ca2685649bd97` |
| partial-v1 | 1 | hono, as above | 100 | `769ea9aeda6e59347d714a564c7bcefb8820445e90546cc541dedde94c7e1c71` |
| partial-toki-v1 | 1 | toki `python-experiment-2026-12-07` `4249a2aeedba739f7cfa3b2c7c1bdb7515c94334` | 100 | `da3c9235326f1b683c8c939f8eb6d426a0ff60ae798c3705824312018890e2c2` |

The private side reading: yotate-video-vault at `4144465b0d45f76a9359ce6750fef06cafc05bff`
(the [30 Nov sweep](./2026-11-30-sweep-step1-private.md)'s commit), with that sweep's hand
labels, unchanged: `judged/labels.json` `977445079778bdbbdcae54bbc0a9a6c4cc77d87bedca00fedffab62bc62ff604`
and `judged/keys.json` `2708af9c0d43d4ad6094cddc001a4df014d71dcaa455f772ff9ce7c11de2d968`.
A labelled unit whose id today's parser does not give at that commit is embedded from the
code the 30 Nov store holds for it (`sweep-data/store.sqlite`, schema 4, opened read-only,
since today's store code opens schema 7 only), whole, cut at line starts if too long; the
Metrics give how many.

## Config

Each arm's config is a base config with two changes, made by `instruction_check.arm_config`:
`version` `<base>-e4-<arm>` (each arm its own data folder) and `embedding_threshold` 0.0 (the
cut is applied afterwards). The runner's retrieval mode adds `-retrieval` to the version. No
other value changes; the full config is in each output's `config`.

| Target | Base | SHA-256 |
|---|---|---|
| hono, and the private reading | `src/toki/configs/v3.toml` | `f4116905141c7789852b4975b54755f8c2ae326663e7572ce56d6d86d12a613b` |
| toki | `experiments/configs/v3-toki.toml` | `3ea11df7fd9cadb4ce16f2f7d007d706b0cf4333d707749be10d33c61768284e` |

v3 is what this repository runs, and hash proof on is how a check runs today (D4). hono's
earlier entries ran v1 and v2, so their pair counts are not directly comparable with this
entry's. v3's `top_k` (10), statement floors and `representation` (`original`, no transform)
hold for both arms. v3 for the private repository: its `source_roots` `["src"]` match at any
depth, as the 30 Nov sweep's roots did.
