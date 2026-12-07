# Phase 1 on Python: v3's thresholds on toki's own code

Do the thresholds `src/toki/configs/v3.toml` carries over from TypeScript hold on Python? The
check that came with toki's Python parser (the record of that work is in `docs/records/`), on
toki's own code: a public repository, cleared for the judge (ADR-0007, ADR-0014, ADR-0020);
the pinned tag and commit reach its public remote when this branch is pushed. On branch `feat/python-parser`, on top of `4249a2a`. The
Question, the Arms, the Dataset snapshot and the Config, with the hashes of the scripts and
the code they run, were committed before any run; Metrics and Decision are added after it.

## Question

v3's statement floors (`min_statements` 5, `min_block_statements` 3), hash proof's node floor
(`hash_min_nodes` 30) and the cosine cut (`embedding_threshold` 0.65) were set on TypeScript
([S18b](./2026-11-23-phase1-thresholds-and-judge.md),
[hash proof](./2026-12-03-fragment-hash-proof-yield.md)); the floors count statements and
named nodes, which depend on the grammar. This entry measures, on toki at its pinned commit:

1. **Grammar comparison** (free). Do the floors cut a similar share of toki's Python units
   as of hono's TypeScript ones?
2. **Retrieval screen** (free). What search hands the judge on every case, by route.
3. **Judged run** (the `claude` CLI). Is v3 precise enough on Python?
4. **Threshold sweep** (cached verdicts, no judge call). Does 0.65 keep every hit of the
   judged run that a cut can lose?
5. **Glob check** (free). Which of toki's files does each Python
   exclude glob v3 adds drop, and does any of them look like real source?

Not measured here: `top_k`, `hash_max_pairs`, `drift_threshold` and every other threshold of
v3, which stay "carried over from TypeScript, not checked on Python"; the judge prompt `p5`
against `p4`, which is its own entry, on hono pairs.

**Routes.** A planted block is copied verbatim, so a run of 4 of its statements with at least
30 named nodes pairs by hash proof at any cosine (ADR-0017). A flag is **hash-route** when its
finding carries a `proof` (the run output's flag), else **cosine-route**; a case is a
**cosine-route hit** when one of its right flags is cosine-route. Every hit is reported by
route. A cut cannot lose a hash-route hit, so the sweep reads cosine-route hits only (the arm
chosen here: not a run with hash proof off, whose proven pairs would need verdicts asked
untold).

**Rules**, each stated before its run:

- **(1) Grammar.** For each floor, toki's share of units under it (functions under 5
  statements, sub-blocks under 3, runs of 4 statements under 30 named nodes) against hono's.
  **Comparable** when the two shares differ by 0.10 or less (absolute); else **differs**. A
  comparable floor is cited in v3's header as checked on Python by this entry; a floor that
  differs stays marked "carried over from TypeScript, not checked on Python", with a backlog
  entry. No floor value is chosen here: a share is not a recall or precision measure.
- **(3) Precision.** The judged run's precision (right flags over actionable flags, both
  routes) is **at least 0.80** (N1, D10 of phase 0). Below it, the outcome is a fail, and the
  decision goes to the user (it decides whether v3 becomes the default config).
- **(4) Cut.** `keeps_all` is the highest cut on the sweep's grid (0, 0.3, 0.4, then 0.05 steps
  to 0.75) that keeps every cosine-route hit of the judged run. **0.65 holds** when
  `keeps_all` is 0.65 or more. A `keeps_all` above 0.65 is reported, not adopted. Below 0.65,
  the reading is `keeps_all`, and since v3 serves TypeScript too, the decision goes to the
  user.
- **(5) Globs.** A glob that matches a file under `src/toki` that is source the package runs
  (not a test, stub or generated file) is **wrong for toki**, and is raised with the user;
  a glob that matches no file of toki is reported as not checked by this look. v3's header
  cites this entry for the globs either way.

**30 judged cases are a sanity check, not a tuning.** The judged run samples 30 of the 100
cases (as `threshold_sweep --sample 30` did on hono); its figures are in-sample, no value is
tuned on them, and a cut above 0.65 is not adopted from them.

**Precision is a lower bound.** A flag is right only when it pairs the planted lines with the
donor's original (`runner.is_right`); a flag on another real near-copy in toki counts wrong.
Wrong flags are listed in the Metrics, not re-labelled.

## Arms

One config, `v3-toki` (below); the runs differ in what they call:

- **grammar** and **globs**: `experiments/python_grammar.py`, one run, toki and hono.
- **retrieval**: `experiments/runner.py --retrieval` on all 100 cases (`FlagAllJudge`: every
  pair search hands the judge is flagged; version `v3-toki-retrieval`).
- **judged**: `experiments/runner.py --sample 30` (seed 20261121), v3-toki's CLI judge.
- **sweep**: `experiments/threshold_sweep.py --dataset partial-toki-v1 --config
  experiments/configs/v3-toki.toml --run <the judged run's JSON>`, on the same 30 cases.

```bash
uv run python -m experiments.python_grammar experiments/logs/runs/2026-12-07-phase1-python-thresholds/grammar.json
uv run python -m experiments.runner experiments/datasets/partial-toki-v1/dataset.json \
    --config experiments/configs/v3-toki.toml --retrieval \
    --out experiments/logs/runs/2026-12-07-phase1-python-thresholds/retrieval.json
uv run python -m experiments.runner experiments/datasets/partial-toki-v1/dataset.json \
    --config experiments/configs/v3-toki.toml --sample 30 \
    --out experiments/logs/runs/2026-12-07-phase1-python-thresholds/judged.json
uv run python -m experiments.threshold_sweep \
    experiments/logs/runs/2026-12-07-phase1-python-thresholds/sweep.json \
    --dataset partial-toki-v1 --config experiments/configs/v3-toki.toml \
    --run experiments/logs/runs/2026-12-07-phase1-python-thresholds/judged.json
```

The scripts, the code they measure and the inputs were frozen before any run (SHA-256):

- `experiments/python_grammar.py` `f2f1f33619123c798931984ff031d30da503dbbb7e7d843c07f89b06639b4a29`
- `experiments/runner.py` `b88b6d187d85216dd88bdeea4ddab43fc7c3938a6109e88454c630617d39f42e`
- `experiments/threshold_sweep.py` `a7cd75613adc72804b00fd9b6e28b9f805750aeeed499976dc131e25f610f3e1`
- `experiments/e2_verdicts.py` `126b4d2d5d82074f5ad7cb084dc46dc09dd488474c0b4a4401a158ef707f3a4c`
- `experiments/align_grid.py` `002e607806fff9eb292374537359925872cd8950ba0e7d6403f06b4e46b649f6`
- `experiments/common.py` `a3503e0f42ad18c86d435c939416fb77e7bf8bd721773a08764f4e8c82b19df4`
- `experiments/target.py` `be546f63627375eeae5d83655f11957a53b82439b1a992ed5a4ac8353a560266`
- `experiments/partial_clones.py` `7521243d41b97b91ed5c1a8ea84f72125b8eb325d205fc89d80e70cfed69ac84`
- `experiments/configs/v3-toki.toml` `3ea11df7fd9cadb4ce16f2f7d007d706b0cf4333d707749be10d33c61768284e`
- `src/toki/configs/v3.toml` `f69d84aeb9fc1d2968072beb54e299e8aff40c6da805a6fea3cf2db1852c30b6`
- `src/toki/pipeline.py` `ebb8ac6c53514af8327cb645193e5c30cb40bc2d0e059faa52d68b6597b92323`
- `src/toki/adapters/py_parser.py` `1a16e449c4693d417d372281e2aedbf381a78461ded56564079782e41ee87119`
- `src/toki/adapters/tree_sitter_common.py` `d64f6b19d5fb9ac1b0d9954e2d417ac29978f13ef8fbde472d64e0a6474961cf`
- `src/toki/adapters/claude_judge.py` `ab8748b76f4f03645e4bac239537351771a70df61e57d0e827667681091ab571`
- `src/toki/stages/prepare.py` `23a50365de8f8a228548dbae3a54ac6e2925504ae27c392807d68cf9c4016749`
- `src/toki/stages/search.py` `cdf02c05c013c762cf2f9fd42f31968c3d5e638a8aa1d6d82164996c014d03d9`
- `experiments/datasets/partial-toki-v1/dataset.json` `da3c9235326f1b683c8c939f8eb6d426a0ff60ae798c3705824312018890e2c2`

The `src/toki/` files are as at `4249a2a`, the pinned commit: the runs measure the code they
read. The 100 patches, concatenated in name order
(`cat experiments/datasets/partial-toki-v1/patches/*.patch | sha256sum`):
`d84297e1d78827c2e6f860699899ea643697f2303db9b3182570e23efc804679`.

## Dataset snapshot

- **Target:** toki, tag `python-experiment-2026-12-07` @
  `4249a2aeedba739f7cfa3b2c7c1bdb7515c94334` (`experiments/target.py`, `TOKI`; until the tag
  is pushed the clone is seeded locally, `experiments/README.md`, "Target"). 165 Python files,
  53 under `src/toki`.
- **`partial-toki-v1`** (`experiments/datasets/partial-toki-v1/`), made by
  `uv run python -m experiments.partial_clones --target toki` (seed 20261121, 100 asked):
  100 cases from 310 donors and 226 hosts. Donors 25 each from `adapters`, `model`, `stages`
  and the top-level modules (`""`; `ports` gives none); hosts in `adapters` 44, `""` 26,
  `stages` 16, `model` 14. Kinds `for` 49, `if` 39, `while` 6, `with` 6; donor statements 3
  (34 cases), 4 (17), 5 or more (49), so 66 donors are long enough for a run of 4. Every patch
  was checked once, by a local script not committed, to apply at the commit, to parse
  (Python's `ast`) and to put the planted lines inside the host function as toki's parser
  reads it: 100 of 100.
- **Comparison:** hono `v4.13.19` @ `676c8f80` (grammar only), under v3.

## Config

`experiments/configs/v3-toki.toml` (version `v3-toki`): `src/toki/configs/v3.toml` with
`source_roots = ["src/toki"]`, so toki's modules are `adapters`, `model`, `ports`, `stages` and
`""`; every other value is v3's (prompt `p5`, hash proof at 30 nodes, cut 0.65, the CLI judge,
`claude-sonnet-5-5`, effort `medium`). The retrieval run's version is `v3-toki-retrieval`
(`runner.retrieval_config`). The grammar comparison reads hono under v3 itself. Each run
output's `config` holds the full mapping.

## Metrics

Runs of 2026-12-07, after the pre-registration commit `d1024c5`, in the order the Arms give:
grammar and globs 00:36 NZDT (4 s), retrieval 00:37 (73 s), the judged run 00:58–01:26 (28
minutes, through the `claude` CLI, after the judge prompt entry's run), the sweep 01:26 (12
s). The frozen files matched the hashes above after the runs; `src/toki/configs/v3.toml` was
then changed in its comments only (this entry is now cited there; no value changed), so its
hash no longer matches. Outputs in
[runs/2026-12-07-phase1-python-thresholds/](./runs/2026-12-07-phase1-python-thresholds/),
each with a `.log` holding its timing: `grammar.json` (SHA-256
`f2b133aad3645c3ece744313a41c479e80f7f7e2be583ee552bf7cfbe3689eda`), `retrieval.json`
(`2f8319e4a85d43ea119a24ca5f465715228c7e38bbabdd8c758007045bf60197`), `judged.json`
(`00d0c4b5b3d977e4991c9ececb4e5e5681802bec672de058c62851e3141ede54`), `sweep.json`
(`4e4a5d2223996ce47feaabb86e6d229cccce09f2f628cb86679e52430ca18edb`).

**(1) Grammar.** toki: 718 functions and 1197 sub-blocks from the 48 files under `src/toki`
that v3-toki indexes, 3705 runs of 4 statements; hono: 805, 1797 and 6219 from 139 files.

| Floor | toki under it | hono under it | Difference | Ruling |
|---|---|---|---|---|
| `min_statements` 5 (functions) | 0.621 | 0.637 | 0.016 | comparable |
| `min_block_statements` 3 (sub-blocks) | 0.664 | 0.620 | 0.044 | comparable |
| `hash_min_nodes` 30 (runs of 4 statements) | 0.253 | 0.436 | 0.183 | **differs** |

Statements per function have the same quantiles in both (10% 1, median 3, 90% 15; mean 5.9
against 6.3). Sub-blocks are a little shorter in toki (mean 3.2 against 3.9). Runs of 4
statements are larger in toki: named nodes at the median 38 against 32, at the 10th
percentile 23 against 18. So floor 30 leaves out a quarter of toki's runs and close to half
of hono's: on Python it hashes more of the code than on TypeScript.

**(2) Retrieval screen**, all 100 cases (`FlagAllJudge`). 99 hits (recall 0.99, MRR 0.99);
718 flags, 99 right. By route: 59 hits hash-route (their right flag carries a proof), 40
cosine-route; of the flags, 59 hash-route and 659 cosine-route. One case failed open,
p014, and so counts as missed: the retrieval judge (`runner.FlagAllJudge.classify`) reads
`pair.scores.cosine`, which raises for a proven pair whose unit is hash-only (under the
statement floor, so with no vector). The fault is in the experiment's retrieval judge, not in
toki's check, which never reads that cosine; p014 is not in the judged sample.

**(3) Judged run**, 30 of the 100 cases (seed 20261121), 313 judge calls, none failed open.

| Reading | Value |
|---|---|
| Hits | 29 of 30 (recall 0.967, MRR 0.967) |
| Flags (actionable) | 29, all right: **precision 1.000** (Wilson 95% lower bound 0.883) |
| Hits by route | **17 hash-route, 12 cosine-route** |
| Verdicts of the flags | `reuse_existing` 18, `extract_shared` 11 |
| Matched-range coverage | 0.957 |

No flag is wrong, so no wrong flag needs listing; precision is a lower bound as the Question
says, and here it is also the highest reading there is. The one miss, p089: the retrieval
screen found its right pair by hash proof (cosine 0.448), and in the judged run search handed
the judge the same 15 pairs, but the judge gave none an actionable verdict. The run output
keeps actionable findings only, so its verdict on that pair is not recorded there.

Cosine of each right flag: the 12 cosine-route ones lie between 0.995 and 1.000; the 17
hash-route ones between 0.428 and 0.695, 16 of them under 0.65.

**(4) Sweep**, on the judged run's cached verdicts. `keeps_all` is **0.75**, the top of the
grid: every cut keeps all 29 hits and all 12 cosine-route hits, with 29 flags and precision
1.000. Judge calls: 313 at 0.65 and at every cut below it (the replay has verdicts only for
the pairs the run judged, at 0.65 or proven), 206 at 0.70 (0.658 of them), 142 at 0.75
(0.454).

**(5) Globs**, on toki at the pinned commit (165 Python files):

| Glob | Files of toki it drops | Under `src/toki` |
|---|---|---|
| `**/test_*.py` | 65, all `tests/test_*.py` | none |
| `**/conftest.py` | 1, `tests/conftest.py` | none |
| `**/*_test.py`, `**/migrations/**/*.py`, `**/*_pb2.py`, `**/*_pb2_grpc.py`, `**/*.pyi`, `**/.venv/**/*.py`, `**/venv/**/*.py`, `**/site-packages/**/*.py`, `**/build/**/*.py` | none | none |

The two globs that match drop test files only, all under `tests/`, which v2's `**/tests/**`
already leaves out.

## Decision

**Each rule, as written before the runs:**

- **(1) Grammar:** `min_statements` 5 and `min_block_statements` 3 are **comparable** (0.016
  and 0.044 from hono's share); v3's header cites this entry for them as checked on Python.
  `hash_min_nodes` 30 **differs** (0.253 against 0.436): it stays marked "carried over from
  TypeScript, not checked on Python", and `docs/backlog.md` has the entry the rule asks for.
- **(3) Precision:** **passes**, 29 of 29 (1.000, a lower bound), over the bar of 0.80.
- **(4) Cut:** **0.65 holds**; `keeps_all` is 0.75, reported, not adopted.
- **(5) Globs:** **no glob is wrong for toki**: none drops a file under `src/toki`.
  `**/test_*.py` and `**/conftest.py` drop test files only; the other 9 match no file of toki
  and are not checked by this look. v3's header cites this entry for the globs.

No value of v3 changes: `src/toki/configs/v3.toml` gets citations in its comments only. As
the Question says, 30 judged cases are a sanity check, not a tuning.

What the rules could not see:

- **The cut was barely tested.** All 12 cosine-route hits sit at cosine 0.995 or more: a
  planted block that is a whole sub-block of its host near-equals the donor's sub-block. A cut
  anywhere on the grid keeps them, so the sweep says only that 0.65 loses none of these, and
  nothing about edited copies or re-implementations in Python, which this planted, verbatim
  set does not hold. The hits a cut could lose on Python are still unmeasured.
- **Hash proof found most of the rest.** 16 of the 17 hash-route hits lie under 0.65, so
  without hash proof the cut would have lost them; on Python, as on TypeScript, a planted block
  inside a larger host is found by its hash, not its cosine.
- **The node floor reaches further on Python.** With a quarter of toki's runs under 30 nodes
  against close to half of hono's, Python proves more runs by hash at the same floor: more
  proven pairs, and more judge calls. Whether that costs precision on real Python code is the
  backlog entry's question; on this set no flag was wrong.
- **The retrieval screen lost one case to the experiment's own retrieval judge** (p014,
  above), not to toki.
