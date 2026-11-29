# The full-repo sweep, step 1: the private half, and the step's Decision

The private half of step 1, on the first-use trial repository. It answers the
[Question of the first entry](./2026-11-29-sweep-step1.md#question), with the scope change
that [the hono rerun](./2026-11-30-sweep-step1-hono-rerun.md#question) records, and writes the
step's Decision over both halves. Under
[ADR-0014](../../docs/decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)
(decisions 4 and 5), this entry holds counts, metrics, the commit and SHA-256 hashes only. It
quotes no code, names nothing from the repository, and holds no prompt, answer or example.
Every output, label and read lies outside this repository, under the repository's data
directory `~/.local/share/yotadiff/yotate-video-vault-9c719b22/experiments/`.

## Question

The same as the [first entry's](./2026-11-29-sweep-step1.md#question): layers, chance
baseline, judging, budget, hand reads, crude fact arms, rule, outcome and readings.

**The rule change (D11, the user, 2026-11-30), recorded in full in the hono rerun's
Question.** The Question says "its file lies under a `source_roots` entry"; `sweep.py` read
that as the top directory. This repository has no top-level `src`: all of its sources sit in
`src` directories below the top. Under the old reading, 0 of its 497 non-test source files
were in scope. Now each root matches at any depth, the roots are configurable (several roots,
the config's `source_roots` by default, overridden by `--root`), and the roles arm reads "the
first directory below the source root" below the matched root. The same change widened
hono's scope, so hono was run again (D12), and that rerun's figures are the public half used
below.

## Arms

As in the first entry, one arm per layer from one run of each script. The SHA-256 hashes were
checked before the run, on branch `test/sweep-step1` off `8b331ba`, uncommitted:

| File | SHA-256 |
|---|---|
| `experiments/sweep.py`, the first entry's run | `a4ecc4005dcfd99888a719cfe822deb86c08c45bc3c9560cd8be6ff90ef96a4e` |
| `experiments/sweep.py`, this run and the hono rerun | `4b83f25ec7a2fa32525f0f0ed2ea1d91bf2f4ea3a7a260cd7059cdcbfa1a732f` |
| `experiments/sweep_judge.py` (unchanged) | `b4a8053b6086b8273a1e14e71308017a45731f0622467cdbedef4deddf48c41c` |
| `experiments/sweep_prompt.py` (unchanged) | `a9511eef5286ea130df6d6d07bf4347a46e7fcf4eb4d0521357c2dbf36708ff5` |
| `c1`, `prompt_sha256()` (unchanged) | `2d2180a88f0a18d917903ec1c9d630a40cc4226b42252d5c57deb1bb603c3ba6` |
| `config/v1.toml` (unchanged) | `6707fab0ed0998da83b1d7239d89be15fc9f5b915b11edc789484ac379d7478b` |

The first entry's readings of the Question's open edges all apply. The hand reads were blind:
the judge's stdout was deleted unread, and every sheet item was read in the private checkout
at the pinned commit and labelled with a one-line reason before `keys.json` was opened. No
label was reused from another run.

## Dataset snapshot

The repository is `yotate-video-vault` at
`4144465b0d45f76a9359ce6750fef06cafc05bff`, its HEAD on 2026-11-30, which is unchanged since
the first-use trial's pin. Build `eefba3c5237846ffa38f59882d9b8f17` was made by `sweep.py` on
2026-11-30 into the data directory's `experiments/sweep-data/` (74 s with indexing, GPU). In
scope, with roots `["src"]` at any depth: 644 functions and 994 blocks. There are 82 non-test
source files outside any `src` directory, and they stay out of scope.

Outputs in the data directory's `experiments/` (`sweep_judge.py --judge` took 280 s), with
SHA-256 hashes:

| File | SHA-256 |
|---|---|
| `sweep-4144465b0d45-candidates.json` (`sweep.py`) | `02328243633abc4f2f37d2dde9a0d2bb7e76664922151727c58c4a1c34c65297` |
| `plan.json` (`sweep_judge.py`, no `--judge`) | `ee080d18044bdac6a3c17c5b17ed5e299bbe18869cd4d77af93f21105c9a9ae6` |
| `judged/run.json` | `f8a343ecd52e0b87d9df7f28632a2a2df19d15b8b038f8ff8c4c7288421788fc` |
| `judged/calls.json` | `f43804a298d9bae52c99d4cc6735f237dfdf18129fb860b376c33bbacb358dce` |
| `judged/judged.json` | `e46677999ca69b12f9cd235edaf63642f4f21d7d09ed60f708d0521393f2228d` |
| `judged/keys.json` | `2708af9c0d43d4ad6094cddc001a4df014d71dcaa455f772ff9ce7c11de2d968` |
| `judged/sheet-copies.json` | `5e0241f6935d171761700149648dd7816bf84d6b037c0d160ee8ed04a6f8a077` |
| `judged/sheet-near_copies.json` | `08ca4a39228c133d1097d090f249b4527425ee2fd4cba52c725598dd00742b61` |
| `judged/sheet-grey_band.json` | `88a5ccbb8fdea54663053e178c0a0c4ccf2e06a6c4959bf8987236e50834a106` |
| `judged/sheet-containers.json` | `00e48145d2c8d99b8b2b294abb4bd5c9f2ad3c2f1dfe5bdf3c50d563b2cac5ae` |
| `judged/sheet-inside_containers.json` | `5937d7f11193cb350cc0cef34eb7029e3c558032bf27a9e1f913f51aae80f8f5` |
| `judged/labels.json` (the hand reads) | `977445079778bdbbdcae54bbc0a9a6c4cc77d87bedca00fedffab62bc62ff604` |
| `judged/reads.json` (labels joined with the keys) | `e04cbe1b550e0a10b2e88428d55019879d231f2e163254bf235f2e8482b17596` |

## Config

`config/v1.toml`, unchanged. Roots: `["src"]`, at any depth. `p1` used `claude-sonnet-5-5`
at effort medium through the CLI judge. `c1` went through `llm.make_ask("cli")` with model
`sonnet`.

## Metrics

**Budget (rule 1).** 255 judge calls of 600, none failed, no cache hits:

| Layer | Budget | Calls | Queue | Reached |
|---|---|---|---|---|
| copies | 150 | 59 | 22 groups | 22 |
| near-copies | 150 | 122 | 87 groups | 87 |
| grey band | 50 | 50 | 50 pairs | 50 |
| containers | 100 | 18 | 18 file pairs | 18 |
| inside containers | 150 | 6 | 6 pairs (1 container) | 1 |

**Chance baseline and containers (rule 3).** The cut holds at match cosine 0.60: 18 real
candidates against a shuffled mean of 2.77 and a 99th percentile of 8.0. Chance explains a
share of 0.15. 5 files are each in 3 or more candidates, and 69 functions are dense. `c1`'s
verdicts on the 18 were: 9 shared vocabulary, 4 mirror, 3 caller and callee, 1 parallel
family and 1 not similar. So one container was delivered. The hand read labels it **not**
worth acting on: two sets of request handlers for different resources, alike in the usual
handler steps but with different checks and fields. Container precision: **0 of 1** (95%
Wilson 0.00–0.79). The 10 decoy candidates read were all labelled not worth acting on. In
general terms they were matched by shared vocabulary or handler shape, or were the two sides
of one interface (client and server).

**Headline (rule 2).** 0 block findings. All 6 pairs inside the delivered container were
judged, and none was confirmed.

**Unit layers (rule 4), hand-read.** Every delivered group was read, since there were fewer
than 20:

| Layer | Groups | Delivered | Worth acting on | Precision (95% Wilson) | Decoys read, worth acting on |
|---|---|---|---|---|---|
| copies | 22 | 15 | 13 | 0.87 (0.62–0.96) | 1 of 10 |
| near-copies | 87 | 14 | 13 | 0.93 (0.69–0.99) | 0 of 10 |

In general terms, what was worth acting on: request and error-handling code repeated across
methods of one class, user-interface handlers and helpers repeated across two components, a
storage-opening routine repeated across two stores, an evaluation harness repeating a
production client's error handling, and request handlers sharing a whole prelude. The
delivered groups labelled not worth acting on were short idiomatic guards, and two parts of
one function. Copy groups by level: 4 function, 18 block. Near-copy groups: 52 function, 35
block.

**Grey band (reading 1).** 1 of 50 is worth acting on (95% Wilson 0.00–0.10): a one-row
fetch shape repeated across getters of one data-access class. `p1` confirmed none of the 50.
The band holds 1,842 function pairs and 1,629 block pairs (3,471 in all), so the 0.85 cut
loses about 70 pairs by the point estimate (at most about 350). The one worth acting on lies
inside a single file, so it is in no container candidate; 2 of the 50 sampled pairs are.
Fewer than 5 of 50: by the reading, the cut does not lose too much here.

**Crude fact arms.** Over the 18 candidates, links would drop 4, roles 12 and dense 8; 15 are
dropped by at least one arm. Roles and dense drop the one delivered container, and links
keeps it. No delivered container is worth acting on, so no arm can raise precision by 10
points, and none drops a container worth acting on. With hono's one container (dense drops
it, links and roles keep it), **no arm earns its place** over both halves.

**Section 1 again (reading 3):**

| Level | Units | Pairs at 0.65 (judged) | Pairs at 0.85 | Fingerprint groups (units) | Largest group at 0.75 | at 0.85 |
|---|---|---|---|---|---|---|
| function | 644 | 1,926 | 84 | 4 (8) | 180 | 7 |
| block | 994 | 1,721 | 92 | 38 (151) | 90 | 9 |

Equal blocks in different functions (block copy groups at 20+ nodes, the count for the two
High backlog entries): **18** here and 14 on hono.

## Decision

**Step 1 fails, and step 2 (design §3) is not triggered.** By the rule, over both halves,
with the hono figures from [the rerun](./2026-11-30-sweep-step1-hono-rerun.md#metrics):

1. **Budget:** holds on both halves: 203 calls on hono and 255 here, each of 600.
2. **Headline:** **fails.** There are 0 block findings reached through a delivered container
   on either repository, against the 3 required.
3. **Containers:** the cut holds against the chance baseline on both halves (hono at 0.70,
   here at 0.60). But the pooled hand-read precision of delivered containers is **0 of 2**,
   against 0.8, so the rule **fails**. `c1` called most candidates shared vocabulary, mirrors
   or caller and callee. The two it delivered were a deprecated copy that its packaging
   requires (hono) and a parallel family of request handlers (here).
4. **Unit layers, pooled:**
   - Copies: 5 of 20 on hono plus 13 of 15 here gives **18 of 35, 0.51** (95% Wilson
     0.36–0.67).
   - Near-copies: 6 of 15 plus 13 of 14 gives **19 of 29, 0.66** (0.47–0.80).
   - Neither reaches 0.8.

Rules 2 and 3 fail and no unit layer passes rule 4, so by the Outcome step 1 fails and step 2
is not triggered.

**What decides it, and what it means for step 2.**

- **The container layer has no support.** Over both repositories it delivered 2 containers
  and 0 block findings. Step 2's container layer (design §3) should not be built on this
  evidence.
- **The unit layers' failure rests on one call.** On the repository the sweep is for, copies
  (0.87) and near-copies (0.93) each clear 0.8 on their own. Pooled, they fall below it
  because of hono's hand reads. There, 15 of 20 copy groups and 5 of 15 near-copy groups pair
  hono's deprecated core adapters with their successor packages, and the reads label those
  not worth acting on (a planned removal, and separate packages that cannot share code).
- **With the opposite call the outcome changes.** Had those pairs been labelled worth acting
  on, the pooled figures would be copies 33 of 35 (0.94) and near-copies 24 of 29 (0.83).
  Both would pass rule 4, and the Outcome would allow a smaller step 2 of the two unit layers
  to be proposed. The rule as written pools the two halves, so this entry reports the fail.
- **What the user decides.** The user may audit those hono labels (D4: the user audits any
  subset). The user may also judge that this repository's own figures are reason enough to
  propose a smaller unit-layer step 2. That would be a new decision, not this rule's outcome.

Reading 1: the grey band loses little on either repository (3 of 50 on hono, 1 of 50 here),
so the 0.85 cut stands. Reading 2 applies: samples this small are a reason to build
report-only at most, not a product precision figure.
