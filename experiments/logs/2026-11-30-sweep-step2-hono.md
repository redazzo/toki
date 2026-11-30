# Baseline: `yotadiff sweep` on hono, step 2's first run

A `baseline` entry: this run decides nothing. It records what the product sweep built in
step 2 ([ADR-0015](../../docs/decisions/0015-report-only-sweep-for-copies-and-near-copies.md);
[record](../../docs/records/2026/2026-11-30-sweep-step2.md)) reports on hono, against step 1's
audited figures, as the step's spec asks (A10). The user approved one run of at most 300 judge
calls on 2026-11-30 (D15). It ran once, on branch `feat/sweep-step2` off `0b37e62`,
uncommitted.

## Question

On hono at the pinned commit, with a deliberate-copies file declaring the core adapters
against their packages and step 1's scope, do the delivered groups include the 5 copy groups
and 9 near-copy groups of step 1's rerun that the user's audit calls worth acting on
([audit](./2026-11-30-sweep-step1-audit.md)), and does the run stay within
`sweep_judge_budget` (300) calls? Where one is missing, why. Also, from the effort's notes:
how many groups the deliberate-copies entry drops, whether it drops whole groups, and how
often a group stays `unjudged`. No decision rule.

## Arms

One arm, `yotadiff sweep` with the code below (SHA-256 of the files the sweep runs through):

| File | SHA-256 |
|---|---|
| `src/yotadiff/pipeline.py` | `ae0e991d91a5839b1f80c3adebb59035ef5794ef2b91bdde394bfa428b2632c8` |
| `src/yotadiff/stages/group.py` | `bc00dae9580f14c4bb930c8903f3c158a35a36b9675b4fde34c4bae167867a7c` |
| `src/yotadiff/stages/deliberate.py` | `e2f7cf4845644a6165388d51344a2b7f63139f16a920301048309e006f06d04c` |
| `src/yotadiff/stages/emit_groups.py` | `215c35f3ceeec9373c35278ff5e6deae33409126bbeb3d4c4fef6971198d6b65` |
| `src/yotadiff/model/sweep.py` | `2b23af53c92288aadd303454f5eb13f2ffa8a267e62ce3b7bb09a23e0f415c78` |
| `src/yotadiff/adapters/sweep_file.py` | `295747c2be338fae8b538ca024cc2b928e765f7b2c3bd6079daf3c745884bc9f` |

The sweep file, `.yotadiff/sweep.toml` (SHA-256
`d04c21510653ac0f9b1f0aad43e485c1786fbcb86775f314ea7bcfb828f2e71e`):

```toml
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]
reason = "the core adapters are deprecated and removed in v5; their separately published packages succeed them and cannot share code with them"
```

## Dataset snapshot

hono `v4.13.19` at `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`, plus one commit that adds only
the sweep file: `92f4a6f5734a646bb97398759486a290e12b0422`, made in a separate local clone
(`.cache/targets/hono-sweep-step2`, branch `sweep-step2`, author and dates fixed) because the
sweep reads the file at the swept commit. Indexed afresh with `yotadiff index` into
`.cache/experiments/sweep-step2-hono/` (build `fc27617d3367442695bd2e92e634b42e`, 27 s, GPU):
240 files, 317 functions and 723 blocks indexed. In scope: 311 functions and 713 blocks, as
in step 1's rerun.

Output: [`runs/2026-11-30-sweep-step2-hono/report.json`](./runs/2026-11-30-sweep-step2-hono/report.json)
(52K, SHA-256 `2c0363e30d922d48fdc5cc80efbff77a2d9b07f5b375b697a73b75865e27f7a2`), the
command's `--out`. The sweep took 7 min 38 s.

## Config

[`experiments/configs/v1-sweep-hono.toml`](../configs/v1-sweep-hono.toml), version
`v1-sweep-hono` (SHA-256 `cc411e0f3e2bffea4398e961a7302131a6527d975ea2fb2a2d5f318ee75d572b`):
`config/v1.toml` with step 1's five extra exclude globs (`**/docs/**`, `**/tmp/**`,
`**/examples/**`, `**/scripts/**`, `**/benchmarks/**`, which step 1's `sweep.py` hard-coded)
and the sweep keys spelled out at their defaults (`sweep_copy_nodes` 20, `sweep_top_k` 10,
`sweep_near_cut` 0.85, `sweep_judge_budget` 300). `p1` with `claude-sonnet-5-5` at effort
medium through the CLI judge.

## Metrics

**Budget.** 98 judge calls of 300, none failed; all 67 queued groups judged
(`judged_groups` 67 of `queue` 67). The groups hold 99 pairs: one pair sits in two groups
(below) and was answered from the cache the second time. A second sweep of the same build,
on a copy of the data directory with a judge that raises on any call, made **no** call and
gave the same 67 groups (spec A5).

**Deliberate copies.** `group` formed 97 groups with 145 pairs: 33 copy and 64 near-copy
groups, the same counts as step 1's rerun. The entry left out 46 pairs and dropped **30 whole
groups**, leaving the 67 queued. Pairs inside one adapter package match one glob only, so the
entry leaves them in, as intended. In none of the 30 dropped groups did the members other
than the centre span two functions, so dropping a whole star lost no pair that re-centring
could have kept: the effort's worry (a centre on one side of the entry, several members on
the other) did not occur on hono.

**Sections.**

| Section | Copy groups | Near-copy groups |
|---|---|---|
| delivered | 5 | 7 |
| intentional (copy groups judged only `intentional`) | 6 | — |
| left out (counted, not listed) | 0 | 49 |
| unjudged | 0 | 0 |

Verdicts over the 99 pairs: 43 `intentional`, 43 `not_similar`, 12 `extract_shared`, 1
`reuse_existing`. No group stayed `unjudged`: no call failed and no stage 7 guardrail dropped
an answer.

**Against step 1's 14 groups worth acting on.** Matched by the units each step 1 item's hand
read covered (`keys.json` of the rerun) against the members of step 2's groups:

| Step 1 item | Step 2 |
|---|---|
| copies-05, -07, -17, -23 | delivered, each as its own copy group (`extract_shared`) |
| copies-26 (jwk/jwt `if@6`) | its copy group is in **intentional** (`p1` called it so, as step 1's decoys); its units also sit in a delivered near-copy group |
| near_copies-02, -07, -10, -12, -13, -20 | delivered |
| near_copies-05 (blocks of `getHeaders` across processors in `adapters/aws-lambda`) | **missing**: its group is left out; the pair step 1 confirmed is now `intentional` (`p1` run to run) |
| near_copies-15 (`Hono.mount` `else@3` against `mount` `if@1`) | **missing** as a group: the pair is now `intentional`; both units are in delivered copy groups (`Hono.mount`/`mount` `if@1` and `else@3`) |
| near_copies-23 (three `if` blocks of `appendTrailingSlash`) | **missing**: the same-function rule, as A10 foresaw. All three blocks sit in one function; step 1 paired them with each other and confirmed it. Step 2 pairs only the centre with the `trimTrailingSlash` blocks, which `p1` called `intentional` |

So 11 of the 14 are reported (10 delivered, 1 in the intentional section), and 3 are not:
one by the rule that no pair joins two units of one function, two by `p1` answering
`intentional` where step 1's run answered `extract_shared`.

**The other delivered groups.** Of the 12 delivered, 10 hold a step 1 item worth acting on.
`decode` against `decodeHeader` (`src/utils/jwt/jwt.ts`, `reuse_existing`) is step 1's
near_copies-24, labelled not worth acting on, delivered again. The copy group of `Hono.mount`
and `mount` `if@1` (38 nodes) was in no step 1 sheet, so it has no label; it is one more block
of the mount copy step 1 confirmed.

**Seen while reading the output.**

- The centre's function: 5 of the 56 near-copy groups have members no pair covers (a member
  in the centre's function), among them the trailing-slash group above.
- A copy pair in a near-copy group: the copy pair `jwt.if@4` ~ `jwk.if@4` also forms the star
  of a near-copy group. `group` keeps copy pairs out of near-copy edges, but the group's
  other edges join both members, and the centre is then paired with the other copy. It is
  reported in both groups and judged once.
- Two pairs of one group with identical code (the `timing.ts` `if@1` blocks) share one verdict
  key, and both were sent to the judge: 98 calls, 97 cached verdicts. Stage 5 attaches cached
  verdicts before the group is judged, so a key first answered inside the group is not reused.
- `best_cosine` can print as `1.0000001192092896` (float32 rounding).

## Decision

None (a baseline). The run took 98 of 300 calls; 11 of step 1's 14 groups worth acting on
are reported and 3 are missing, each for a reason named above.
