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
