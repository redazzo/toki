# Phase 1: gte-modernbert on the real changes of the earlier trials

Does the [CPU model cut](./2026-12-27-phase1-cpu-model-cut.md)'s result hold outside its
planted copies? That entry recommended gte-modernbert at a cut of 0.75 (or 0.80) for machines
without a GPU, on four datasets of planted copies in hono and toki, with the cut tuned on
the same cases. The user asked to "try it on the other projects we tried as well": this
entry runs gte-modernbert on the real commits the four trials of 2026-12-09 checked (toki,
hono, TanStack Query and redis-py), and compares its findings with those `v6`'s embedding
gave on the same commits. On branch `claude/project-thread-ahc0om`, on top of `34b45c1`. The
Question, Arms, Dataset snapshot and Config were written and committed before any run;
Metrics and Decision were added after. Nothing ships here and the default config does not
change.

## Question

On real changes, at the cuts the CPU model cut entry named (0.75 and 0.80): how many of the
copies that `v6`'s embedding showed, and a reader called real, does gte-modernbert still
show; and how many findings does it show beside them?

**The reference** is not run again: it is the saved check runs the
[v6 cut entry](./2026-12-14-phase1-v6-cut.md) collected
(`runs/2026-12-14-phase1-v6-cut/pairs.json.gz`), made on a GPU with Qwen3-Embedding-0.6B
and the embedding instruction at cut 0.70, under the trials' `v4`- and `v5`-based configs.
Each of its results is a finding after stage 8's merges. A covered commit was checked by 5
to 14 saved runs (the trials, their replays and repeats under other judge prompts), whose
findings differ a little near the cut (the runs of one redis-py check show 191 to 218). So
the **reference's findings** of a check are counted as the median over its runs.

**Labels** are the v6 cut entry's (`measure.py`'s `distinct`, with its hand reads applied):
a pair of units is a **labelled copy** when the user, the p6 replay review, a named item, an
agent's decision or a hand read called it real. Labels exist only for pairs the reference
showed, so this entry cannot count a copy that gte-modernbert finds and `v6` misses. A
labelled copy is **proven** when every saved result of it was proven by hash, else it is a
**cosine-route** copy. Proof does not depend on the model, so the rule counts cosine-route
copies and the proven ones are reported as a check of the driver.

**gte-modernbert's findings at cut c** on a check: the driver runs the check once with no
cosine cut, takes the pairs handed to stage 8, and gives stage 8 (`merge_emit`, as it is on
this branch) those proven or with a cosine of at least c. A labelled copy is **kept at c**
when, in every covered check whose saved runs showed it, one of those findings is on the same
two functions (file and function, either order; a finding on a sub-block counts for its
function, since the widest pair of a merge group can differ between models).

**The rule (assumed by the session, 2026-12-28; the user decides what ships), stated before
any run.** Pooled over the covered checks, a cut **holds on real changes** when
gte-modernbert

1. keeps at least **90%** of the reference's cosine-route labelled copies, and
2. shows at most **1.25 times** the reference's findings.

The entry says for 0.75 and for 0.80 whether it holds. The factor is 1.25 and not 1.0
because the two sides are not made alike: the reference's stage 8 ran on older code with the
judge between, and its runs disagree with each other by a few findings.

**Reported beside the rule, deciding nothing:** the same two figures per project; the
**matched cut on real changes** (the lowest cut from 0.60 to 0.90 at which gte-modernbert
shows no more findings than the reference, pooled) and the copies kept there; proven copies
kept; how many of the pairs labelled *not* a copy it still shows; the copies lost at 0.75
and 0.80, by name; findings per check at 0.70, 0.75 and 0.80; each index's and each check's
seconds on this machine; and the share of the reference's new units that the capture has as
a new unit (if the parser's symbols or the roots had drifted since the trials, this share
would be low and the comparison would mean little; under 90% for a project is said in
Metrics).

**Expected.** On planted copies gte-modernbert at 0.75 kept 98% of the hits, with more
Python pairs than the reference. Real changes are noisier than planted ones and redis-py is
Python, so I expect 0.75 to keep the copies and to fail the findings bound on redis-py, and
0.80 to pass both pooled. I am not confident of either.

## Arms

- **Reference**: `v6`'s embedding, from the saved runs, not run.
- **gte**: `Alibaba-NLP/gte-modernbert-base`, no instruction, run here on CPU.

UniXcoder, the other model of the CPU model cut entry, is not run: that entry recommended
gte-modernbert, and the user's ask is about the recommendation.

## Dataset snapshot

The committed checks of the saved runs: 32 pairs of base and head commit, in four projects.
The driver fetches both commits of each from the project's public repository. A probe on
2026-12-28 fetched 24 and was refused 8, which are the trials' planted commits (made in the
trial clones and never pushed), two per project:

| Project | Repository | Covered checks (head) | Not on GitHub (head) |
|---|---|---|---|
| hono | `honojs/hono` | `00ee875728`, `16321afd47`, `38f756dd92`, `64d4cd2234`, `a194628797` | `0c2c365ec4`, `b9608de7f1` |
| query | `TanStack/query` | `00dc8de8fe`, `0992a92914`, `1f8d134ea3`, `2ce51902de`, `7ea0278558`, `c20886163a`, `ed20b6d754` | `ab57b9a80e`, `95d3fb2b0a` |
| redis-py | `redis/redis-py` | `0f3a2ebd6e`, `2669787b7c`, `30bd3cf671`, `34be893e37`, `b30380dd79`, `d6e0669120`, `5f4ded8294` | `061287789d`, `02ac2fe217` |
| toki | `redazzo/toki` | `4c922fffee`, `f5d81a4c09`, `c6eb9ae988`, `a1bfea0b4f`, `48ad4a07b6` | `fd99638c9e`, `ab09b35a97` |

On the 24 covered checks the saved runs hold 755 distinct pairs (redis-py 474, toki 137,
hono 93, query 51), of which 45 are labelled copies: 39 by the cosine route (hono 20,
redis-py 17, query 1, toki 1) and 6 proven. None of the 45 is one of the v6 cut entry's
three planted pairs. (Counted from the saved file before any run, with no model.)

Not covered: the 8 planted checks above; the saved runs of snapshots (uncommitted work,
whose trees were not kept); and the trial on a non-public repository, which no saved run in
this tree holds and which is not fetched (ADR-0034, decision 8).

## Config

`v6` (`src/toki/configs/v6.toml`) with:

- `embedding_model` `Alibaba-NLP/gte-modernbert-base` and no `embedding_instruction`;
- `embedding_threshold` 0.0 (the cut is applied after, per cut from 0.60 to 0.90);
- `time_budget_s` 7200, so no check on a CPU fails open for time;
- each trial's `source_roots` and extra `exclude_globs`, from its record
  (`docs/records/2026/2026-12-09-*-trial/README.md`): hono `src` and `adapters`, less
  `benchmarks/**`, `runtime-tests/**`, `perf-measures/**`, `build/**`; toki `src/toki`, less
  `experiments/**`; redis-py `redis`; query its `packages/*/src` directories at each base,
  less `examples/**`;
- `version` `cpu-gte-real-<project>`.

The trials ran under `v4`; `v6` embeds as `v4` does but for the model here, and differs in
its Python globs (`v5`) and the judge's keys, which are gone. query's trial also set
`module_map = "repository"`, which stage 8 reads for a finding's modules and, as I read it,
not for its merges; it is left at the default.

The driver is `runs/2026-12-28-phase1-cpu-model-real-changes/driver/real_changes.py`, a
one-off kept as it ran. Its clones, indexes and stores are outside this working tree.
