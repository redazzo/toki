# The full-repo sweep, step 1: the public half again, roots at any depth

The public half of step 1 run again on hono under a changed `sweep.py`. It answers the
[Question of the first entry](./2026-11-29-sweep-step1.md#question), unchanged except for the
scope's roots (below). For the step's Decision, **this entry's hono figures supersede the
first entry's**. The first entry and its runs are left as they were (append-only). The
private half is
[`2026-11-30-sweep-step1-private.md`](./2026-11-30-sweep-step1-private.md), which writes the
Decision.

## Question

The same as the [first entry's](./2026-11-29-sweep-step1.md#question): layers, chance
baseline, judging, budget, hand reads, crude fact arms, rule, outcome and readings.

**The one change: scope roots (D11, the user, 2026-11-30).** The Question says a unit is in
scope when "its file lies under a `source_roots` entry". `sweep.py` read that as the file's
top directory (`common.under_roots`). The trial repository keeps every source in `src`
directories below the top, so under that reading the private half had no unit in scope. The
user ruled: a root matches **at any depth**, and the roots must be **configurable, several of
them**. Now `sweep.py` matches each root at any depth: `src` matches `src/…` and `a/b/src/…`,
and a root with a slash matches that path at any depth. The roots default to the config's
`source_roots` (`["src"]`), a repeatable `--root` overrides them, and the candidates JSON
records them as `roots`. The roles arm's "first directory below their source root" is read
below the matched root. Nothing else in the rule changed.

Under the new code, hono's scope grows from 292 to 311 functions and from 682 to 713 blocks.
The extra units are hono's adapter packages (`adapters/*/src/`), which the old reading left
out. So S6's figures are not this code's, and the user chose to run hono again (D12).

## Arms

As in the first entry, one arm per layer from one run of each script. Written before the run
(2026-11-30), on branch `test/sweep-step1` off `8b331ba`, uncommitted. SHA-256:

| File | SHA-256 |
|---|---|
| `experiments/sweep.py`, the first entry's run | `a4ecc4005dcfd99888a719cfe822deb86c08c45bc3c9560cd8be6ff90ef96a4e` |
| `experiments/sweep.py`, this run (roots at any depth) | `4b83f25ec7a2fa32525f0f0ed2ea1d91bf2f4ea3a7a260cd7059cdcbfa1a732f` |
| `experiments/sweep_judge.py` (unchanged) | `b4a8053b6086b8273a1e14e71308017a45731f0622467cdbedef4deddf48c41c` |
| `experiments/sweep_prompt.py` (unchanged) | `a9511eef5286ea130df6d6d07bf4347a46e7fcf4eb4d0521357c2dbf36708ff5` |
| `c1`, `prompt_sha256()` (unchanged) | `2d2180a88f0a18d917903ec1c9d630a40cc4226b42252d5c57deb1bb603c3ba6` |
| `config/v1.toml` (unchanged) | `6707fab0ed0998da83b1d7239d89be15fc9f5b915b11edc789484ac379d7478b` |

The first entry's readings of the Question's open edges (its Arms, "Where the Question was
silent") all still apply.

**Hand reads.** The reads were blind as in the first entry, with two exceptions:

- Labels were reused for sheet items whose read set is exactly the same unit pair or group
  as an item the first entry labelled: 21 of 111 (10 copies, 8 near-copies, 3 grey-band
  pairs). The other 90 were read fresh at the commit before `keys.json` was opened.
- **Blinding slip:** `sweep_judge.py` prints each call's verdict to stdout, and the first 10
  lines (10 copy pairs) were seen before labelling. Nine of those 10 are pairs of the same
  function in hono's deprecated core adapters and their successor packages, and all such
  pairs got one label for one reason, whatever the verdict (below). The tenth is a reused
  jwk/jwt label. The stdout file was not kept: `calls.json` holds the same verdicts.

## Dataset snapshot

hono `v4.13.19` at `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`. This is the same build as the
first entry (`47c4d76148df482c939390faffe1f4b6`, `.cache/experiments/sweep-hono-v1/`); the
build does not depend on the roots. In scope: 311 functions and 713 blocks.

Outputs are in
[`runs/2026-11-30-sweep-step1-hono-rerun/`](./runs/2026-11-30-sweep-step1-hono-rerun/) (484K).
`sweep_judge.py --judge` took 246 s. SHA-256:

| File | SHA-256 |
|---|---|
| `candidates.json` (`sweep.py`) | `4bc42cd4eff971ee73a5eec42d1540ec460da91ee4c63abe1ba89ca9c9fd6742` |
| `plan.json` (`sweep_judge.py`, no `--judge`) | `6e975aa7b11aeedb308a8fe4dafcca0535e7e89746d9229d6bd1ca917f017299` |
| `run.json` | `ebf4396eb42e50e5cec84df58455397436f2b5b2f4fdb80137bb32908bdb71cd` |
| `calls.json` | `e5caab6e6c98587074dd853199572c0432b7e501e78de8fe193328a1942464ca` |
| `judged.json` | `34d40f79fbb2d1a253b45365d75ee985a781cb17696c6b9e6dad3f9642aba890` |
| `keys.json` | `83ca4ccfcd29fbb29a5782ed0d51bff60be0fffb2406ee17bdae5646ef70c1e3` |
| `labels.json` (the hand reads, written before `keys.json` was opened) | `ca55434cd328bc3e7251117f167ca131e91df634cad9aaa52ffb3a27f6fed235` |
| `reads.json` (labels joined with the keys) | `5fdb7267166e807b6346d979a26dc87a5c28b78627da38ca419fc707888605ec` |

The five `sheet-<layer>.json` files are there too.

## Config

`config/v1.toml`, unchanged, as in the first entry. Roots: `["src"]`, the config's
`source_roots`, matched at any depth (no `--root`). `p1` used `claude-sonnet-5-5` at effort
medium through the CLI judge. `c1` went through `llm.make_ask("cli")` with model `sonnet`.

## Metrics

**Budget (rule 1).** 203 judge calls of 600, none failed, no cache hits:

| Layer | Budget | Calls | Queue | Reached |
|---|---|---|---|---|
| copies | 150 | 33 | 33 groups | 33 |
| near-copies | 150 | 119 | 64 groups | 64 |
| grey band | 50 | 50 | 50 pairs | 50 |
| containers | 100 | 1 | 1 file pair | 1 |
| inside containers | 150 | 0 | 6 pairs, all answered in earlier layers | 1 |

**Chance baseline and containers (rule 3).** The cut first holds at match cosine 0.70:

| Match cosine | Real candidates | Shuffles' mean | 99th percentile | Mean / real |
|---|---|---|---|---|
| 0.60 | 2 | 0.26 | 2.00 | 0.13 |
| 0.65 | 1 | 0.03 | 1.00 | 0.03 |
| 0.70 | 1 | 0.01 | 0.01 | 0.01 |

The one candidate at 0.70 is the AWS Lambda handler file in the deprecated core adapter
(`src/adapter/aws-lambda/handler.ts`) against its successor package
(`adapters/aws-lambda/src/handler.ts`). `c1` called it `duplicated_abstraction`, so it was
delivered. The hand read labels it **not** worth acting on: the core adapter is marked
`@deprecated` and is removed in v5 in favour of the separately published `@hono/aws-lambda`,
and the two packages cannot share the code. Container precision on hono: **0 of 1** (95%
Wilson 0.00–0.79). Fact arms: links and roles keep it, dense drops it. 65 functions are
dense.

**Headline (rule 2).** 0 block findings. The 6 pairs inside the one container were all
answered in the copy layer and lie in copy groups, so none counts.

**Unit layers (rule 4), hand-read.** The sample was 20 of the 24 delivered copy groups
(seeded) and all 15 delivered near-copy groups:

| Layer | Groups | Delivered | Read | Worth acting on | Precision (95% Wilson) | Decoys read, worth acting on |
|---|---|---|---|---|---|---|
| copies | 33 | 24 | 20 | 5 | 0.25 (0.11–0.47) | 5 of 9 |
| near-copies | 64 | 15 | 15 | 6 | 0.40 (0.20–0.64) | 0 of 10 |

Most of the change from the first entry comes from the adapter copies the wider scope brings
in. 15 of the 20 copy groups read, and 5 of the 15 near-copy groups, pair a function or block
of a deprecated core adapter with the same one in its successor package (aws-lambda, bun,
cloudflare-workers, deno, lambda-edge). All are labelled **not** worth acting on, for the
reason given for the container. This is the call that decides these layers. Had they been
labelled worth acting on, copies would be 20 of 20 and near-copies 11 of 15 (0.73). The 5
copy groups worth acting on are the jwk/jwt, MountOptions and CSS-slug blocks the first entry
found. `p1` again called 5 of those exact copies `intentional` (the decoys).

**Grey band (reading 1).** 3 of 50 are worth acting on (95% Wilson 0.02–0.16). The band
holds 992 pairs (445 function, 547 block), so the 0.85 cut loses about 60 pairs by the point
estimate (at most about 160). The 3 are `getCookie` and `getSignedCookie`, `generateCookie`
and `generateSignedCookie` (bodies equal bar the plain or signed parser and serialiser), and
`Hono.mount`'s handler against the mount middleware. `p1` confirmed exactly these 3. None of
the 3 lies in a container candidate; 2 of the 50 sampled pairs do. Fewer than 5 of 50, so by
the reading the cut does not lose too much on hono.

**Crude fact arms.** One delivered container, labelled not worth acting on. The dense arm
drops it, while links and roles keep it. With the dense filter there are no delivered
containers to measure precision on, and no container worth acting on is dropped. One
candidate is too few for the arm's 10-point test to mean anything, so no arm earns its place
on hono alone.

**Section 1 again (reading 3):**

| Level | Units | Pairs at 0.65 (judged) | Pairs at 0.85 | Fingerprint groups (units) | Largest group at 0.75 | at 0.85 |
|---|---|---|---|---|---|---|
| function | 311 | 529 | 84 | 19 (38) | 11 | 8 |
| block | 713 | 773 | 330 | 47 (95) | 26 | 24 |

Equal blocks in different functions (block copy groups at 20+ nodes): 14. Function-level
copy groups: 19, all of them adapter copies.

**Found while reading, not part of the rule.** `p1` confirmed most of the deprecated-adapter
copies (`reuse_existing`) and called others `intentional`. Neither verdict knows about a
planned removal. A product sweep would need a way to mark a known parallel copy as
suppressed.

## Decision

**Deferred to the private half's entry**, which applies the rule over both halves with these
hono figures:

1. **Budget:** 203 of 600 calls; holds.
2. **Headline:** 0 block findings on hono.
3. **Containers:** the cut holds at 0.70, with one real candidate against a 99th percentile
   of 0.01. Hand-read precision is 0 of 1.
4. **Unit layers:** copies 5 of 20 and near-copies 6 of 15, to be pooled.

Reading 1: 3 of 50 grey-band pairs are worth acting on, under the reading's bar of 5.
