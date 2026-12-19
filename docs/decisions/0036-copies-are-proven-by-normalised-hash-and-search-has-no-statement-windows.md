---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0036: Copies are proven by an equal normalised hash of a statement run, and search compares units only, with no statement windows

- **Status:** Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day and of its decision D2 (tuned values move out of ADRs). Written under autopilot;
  the user reads the text in the effort's report, and the merge answer is the acceptance.
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0016](./0016-no-statement-windows.md), whole, with its amendment of 2026-12-14: its
  decision 2 (the delivery rule's embedding condition) lapsed with the judge, and its
  decision 4 (exact normalised matching left open) was settled by ADR-0017.
  [ADR-0017](./0017-prove-copies-by-normalised-hash.md), whole, with its amendment of
  2026-12-14: its decision 8 (what the judge is told) and the judge's part of decisions 9
  and 11 lapsed with the judge; the run length, the node floor and the cap (decisions 1, 3
  and 6) are named here as settings, and their values move to the references that own
  them. The decision map below says where each went.
- **Builds on:** [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md)
  (hash pairs join in the `search` filter, and the lookup goes through the `Store` port;
  no new stage), [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md)
  (a proven finding is shown like any other, and the caller decides it), and
  [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decisions
  5 and 7 (a build is published whole; a change to what a build holds bumps the index
  format number).

## Context

How the diff check finds copies that its cosine path does not was decided in two ADRs a
day apart. ADR-0016 (2026-12-03) removed statement windows, embedded spans of statements
that ADR-0008 had added: on `fragments-real-v1`, copied fragments harvested from three
public repositories, windows reached 76 of 126 duplications against a bar of 0.9, one case
over v1's units alone, and added 1.3 to 1.7 pairs a control patch against a limit of 1.0
([real search](../../experiments/logs/2026-12-02-fragment-real-search.md)). ADR-0017
(2026-12-03) then proved copies by an equal hash of normalised statement runs, measured in
a pre-registered run: runs at a floor of 30 named nodes reached 12 of the 14 worth copies
that the statement floor drops, at under 1.0 hash pairs a patch on each repository
([yield and cost](../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md)).

Both were amended on 2026-12-14 when ADR-0027 removed the judge, and three things in them
no longer hold together:

- **Judge residue.** ADR-0017's title says a proof "is told to the judge", its decision 8
  fixes the judge prompt's templates by their hashes, and its invariant says "every pair is
  judged"; ADR-0016's invariant says every vector belongs to a unit that "can be judged".
  The amendments lapse these, but a reader meets them first.
- **Values frozen as decisions.** ADR-0017 fixes runs of 4 statements (decision 1), a floor
  of 30 named nodes (decision 3) and a cap of 3 (decision 6), and ADR-0016 names the config
  keys of a level that no longer exists. A measured better floor, on Python for instance
  (backlog, "Hash proof's node floor on Python"), would go against an accepted ADR, though
  `src/toki/configs/` and the experiment logs already trace each value.
- **One subject in two files.** ADR-0016 left exact normalised matching open (decision 4)
  and ADR-0017 settled it, amending ADR-0016's decision 2 along the way.

On 2026-12-20 the user approved restating the ADRs in force one per subject, with tuned
values owned by the docs that already own them (D2). This ADR restates how the check finds
copies beyond its cosine path: units only for the embedding, and runs, hashed, for proof.

## Decision

In the context of stages 2 to 5 of the diff check, facing two ADRs on one subject that
still describe a judge and fix three tuned values, we decided for **one statement: search
embeds and compares units only, with no statement windows, and with hash proof on, equal
normalised hashes of statement runs pair two functions as a proven copy whatever their
cosine, within a cap** (and against amending ADR-0016 and ADR-0017 again) to achieve one
file that is true of the code with no judge in it, accepting that the run length, the
floor and the cap are found in the references that own them, not here.

### Units only

1. **No statement windows.** The index holds functions and sub-blocks, and search compares
   functions with functions and sub-blocks with sub-blocks. There is no window level, no
   window search, no window score on a pair or in a finding, and no `windows_enabled` or
   `window_threshold` setting: a config that sets either is refused as naming an unknown
   key. Every vector in the index belongs to a unit that can be suppressed, cached and
   reported.
2. **A fragment no unit and no run lines up with is an accepted miss.** A copied run of
   statements that is neither a whole function nor a sub-block, inside a function whose
   unit pairs with no donor, and that no equal run proves, is not found: precision before
   recall (N1). Edited copies of that kind have no search path; copies that differ by an
   insert or a delete are left to the cosine path.

### Hash proof

3. **Runs within units, hashed, not embedded.** A statement run is `RUN_LENGTH`
   consecutive statements (stride 1) of the flat statements of a function or a sub-block,
   so code in a callback's sub-block has runs too; a unit with fewer statements has none.
   A run belongs to the function it sits in. It has no vector, no score and no threshold,
   is not an index level, and is never reported itself: two runs pair only when their
   hashes are equal. Whole-unit hashes are not built: they reached 9 of the 14 worth copies,
   under the run's bar of 10.
4. **The floor, and hash-only units.** A run is hashed and paired only when the named nodes
   of its statements (`named_nodes`) reach `hash_min_nodes`, on both runs of a pair. F4's
   statement floor stays for the cosine path. A unit under F4's floor that holds such a run
   is kept as a hash-only unit: stored whole, so stage 8 and the caller see its code, but
   with no vector, so the cosine path skips it; the function of a kept sub-block with a run
   is kept too, so that the run's function is at hand. A run with a statement whose node
   count is unknown is not hashed.
5. **The hash, and verbatim against renamed.** A run's fingerprint is `code_fingerprint` of
   its normalised tokens: identifiers numbered by first use within the run, literals by
   type, comments and layout dropped (`tokens_fingerprint`). A second hash of the raw token
   texts (`raw_fingerprint`) tells the form: a proof is **verbatim** when every run of its
   region (decision 7) has equal raw hashes too, else **renamed**. An equal normalised hash
   also covers code of the same shape and different content; the form says which it is
   not.
6. **Pairs.** In `search`, a diff function's run whose fingerprint equals an indexed
   function's run, or another diff function's, pairs the two functions whatever their
   cosine. Hash pairs keep the cosine path's rules: a run of a unit or function in
   `DiffUnits.excluded` never pairs, so a renamed or moved function never pairs with its own
   past; two diff functions in the same file whose lines overlap never pair. Runs pair
   across levels (a sub-block's run with a function's), but the pair is always function to
   function. Equal runs between the same two functions make one pair, and a hash pair and a
   cosine pair of the same two units merge into one pair, proven.
7. **The proof and its region.** A proven pair carries a proof: its form, the size of its
   bucket (decision 8), its region and the identifier and literal texts that differ there.
   The region is one stretch of equal runs at one line offset, each overlapping the stretch
   so far, that holds the largest run (most named nodes); it never spans the code between
   two separate equal runs. The pair's ranges are its stretches, the region first kept
   (where a finding points is ADR-0035, decision 3). Stage 6 does not run on a proven pair.
   Its cosine is the two units' vectors' cosine, or none when either side is hash-only. The
   [findings schema](../reference/diff-check-pipeline.md#findings-schema) owns the keys.
8. **The cap.** For each diff function and each fingerprint, the bucket is the other
   functions holding an equal run at the floor; the function takes the nearest member of
   each bucket: an indexed function before another function of the same diff, so two new
   copies of an existing function each name the original rather than each other; then the
   function in the same module (the F14 fallback's, `module_of`, whatever the config's
   module map), then the one sharing the most directories, then by path.
   Of those it makes at most `hash_max_pairs` pairs, largest run first. A diff function can
   also be the match of other diff functions' pairs, so it can be in more, but proven pairs
   stay bounded by `hash_max_pairs` times the number of diff functions.
9. **Old copies are not re-flagged.** A `modified` function whose base version already held
   a run of the same fingerprint is not paired by that fingerprint: the copy was already
   there.
10. **Suppression keys.** A proven pair's suppression entry is keyed on both units'
    normalised-code fingerprints, as any pair's is, so it survives a move or a rename (F10).
    When the two fingerprints are equal (two whole copies), it is keyed on both units'
    location ids instead, so one entry does not cover every whole copy in the bucket; that
    entry does not survive a move or a rename. A proven pair's entry has no vectors and no
    drift check: the equal hash is checked again on every run.
11. **Off in `Config`, on in shipped configs from `v2`.** `hash_min_nodes` is 0 in
    `Config`'s defaults, which turns hash proof off: then `prepare` hashes nothing, the
    store is not asked, and every finding's `proof` is null. Every shipped config from `v2`
    on sets it. A build holds its runs' hashes and its hash-only units, published with it
    and keyed with it (ADR-0040, decisions 5 and 7).

### Where the values live

12. **The run length, the floor and the cap are settings, not decisions.** The run length
    is the constant `RUN_LENGTH` (`model/units.py`); the
    [pipeline reference](../reference/diff-check-pipeline.md#2-prepareunits-config---tupleunit-)
    owns its value and links the experiment that chose it. The floor (`hash_min_nodes`)
    and the cap (`hash_max_pairs`) are config settings; the
    [configuration reference](../reference/configuration.md#versions) owns each shipped
    config's values and links the experiments that chose them. A new floor or cap is a new
    config version (N4) with its own log, not a new ADR. A new run length changes every
    stored hash, so it comes with its own log and bumps the index format number (ADR-0040,
    decision 7), so no build hashed under the old length is reused.

### Alternatives considered

- **Amend ADR-0016 and ADR-0017 in place.** ADR-0017 would need a second amendment to drop
  the judge from its title and invariants and a third to free its values; the reader would
  still read two files and two amendments.
- **Keep windows built but off, or keep them for edited copies.** As ADR-0016 found: code
  across the model, two stages, the composition root and two adapters for a path no config
  turns on; the edited cases' better showing rested on 20 cases outside the rule, with
  control cost over the limit.
- **Whole-unit hashes.** The smaller build, but they reached 9 of the 14 worth copies: a
  unit hash takes in the signature, and short copies are mostly equal runs inside unequal
  functions.
- **No cap, or one pair per bucket only.** Does not bound a long diff function whose runs
  fall in many buckets.
- **Keep the values in the ADR.** A measured better floor or cap would then need an ADR,
  though the configs and the experiment logs already trace each value.

## Consequences

- **Positive:** one file says how the check finds copies beyond its cosine path, with no
  judge in it. Short copies under F4's floor reach the caller as proven pairs, verbatim or
  renamed. A lookup costs little and needs no embedding; findings are bounded per diff
  function. A floor or cap chosen by a new measurement ships as a config version.
- **Negative / accepted trade-offs:** a copied fragment that lines up with no unit and has
  no equal run is missed, and edited copies of that kind have no search path. The store
  holds a hashes table and hash-only units, and refuses a statement without a node count
  (the model type still allows none; see the backlog). A finding's cosine may be null. The
  yield was measured on a set harvested by equal runs, so it is by construction there; the
  floor was chosen on TypeScript and is carried over to Python unchecked. A proof shows
  copying, not that sharing is right: 67 of the set's 162 hash-equal duplications were
  labelled not worth acting on, and the caller decides each (ADR-0035). The vector index
  still ignores, and prunes, the `window` files of builds made before windows were removed.
- **Invariants this protects:** the index holds units only, and every vector belongs to
  one; a run is never embedded, scored or reported itself; a hash pair never matches an
  excluded id; a proven pair is function to function; at most `hash_max_pairs` hash pairs
  are made for each diff function; with `hash_min_nodes = 0` the check's output is as
  without hash proof, with a null `proof`; no build is reused across a change of run
  length.

## Decision map

Every decision of the ADRs this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0016 d1 (no statement windows: no level, search, score or settings) | d1 |
| ADR-0016 d2 (the delivery rule's embedding condition is the cosine reaching `embedding_threshold`) | lapsed: there is no delivery rule (ADR-0016's amendment of 2026-12-14); the cut is search's cut (ADR-0035, decision 10) |
| ADR-0016 d3 (a missed fragment is an accepted miss under N1; copies under `min_statements` not decided there) | d2; copies under the statement floor are reached by hash-only units (d4) |
| ADR-0016 d4 (exact normalised matching left open for its own ADR) | done, not restated: settled by ADR-0017, now d3 to d11 |
| ADR-0016 Amends line on ADR-0013 d2 (`--if-missing` reuses a build by commit and config alone) | lapsed: ADR-0013 was superseded by ADR-0022, whose build key holds (now ADR-0040 d7) |
| ADR-0016 consequences (the store's `windows` count kept, written NULL; the vector index ignores and prunes `window` files; the windows runners deleted) | the vector index's part in this ADR's consequences; the store's column went with the one-layout schema (ADR-0022); the runners' deletion is done, not restated |
| ADR-0016 invariant (every vector belongs to a unit that can be judged, suppressed, cached and reported) | d1, with "judged" dropped |
| ADR-0016 amendment 2026-12-14 (d2 lapses; `embedding_threshold` is search's cut; every pair over it is shown) | d2 lapsed above; the cut and showing every pair are ADR-0035, decisions 4 and 10 |
| ADR-0017 d1 (runs of 4 statements, stride 1, within functions and sub-blocks; no whole-unit hashes; a run belongs to its function; a pair's ranges are the runs' lines) | d3 and d7; the length is `RUN_LENGTH`, its value owned by the pipeline reference (d12) |
| ADR-0017 d2 (runs are not windows: hashed, no vector, score or threshold, not an index level, never judged or reported) | d3, with "judged" dropped |
| ADR-0017 d3 (a floor of 30 named nodes on both runs; F4's floor stays for the cosine path; hash-only units) | d4; the value is `hash_min_nodes`, owned by the configuration reference (d12) |
| ADR-0017 d4 (the hash; verbatim against renamed; a second raw hash) | d5 |
| ADR-0017 d5 (pairs in `search` whatever the cosine; excluded and overlap rules; across levels; merging) | d6 |
| ADR-0017 d6 (one pair per bucket by nearness, indexed first; at most 3, largest run first; the bucket size recorded) | d8 and d7; the value is `hash_max_pairs`, owned by the configuration reference (d12) |
| ADR-0017 d7 (old copies are not re-flagged) | d9 |
| ADR-0017 d8 (the region told: the stretch holding the largest run) | d7 |
| ADR-0017 d8 (the judge told the proof as prompt `p4`; templates and their hashes; `not_similar` ruled out) | lapsed: there is no judge (ADR-0017's amendment of 2026-12-14; ADR-0035, decision 1) |
| ADR-0017 d9 (a finding's `proof`, null cosine for a hash-only unit, ranges source `proof`; stage 6 skips a proven pair; merging prefers a proven pair) | d7; merging and where a finding points are ADR-0035, decision 3 |
| ADR-0017 d9 (the delivery rule takes the proof in place of the score conditions) | lapsed: there is no delivery rule (ADR-0017's amendment of 2026-12-14) |
| ADR-0017 d10 (suppression keys; location ids for two whole copies; no drift check) | d10 |
| ADR-0017 d11 (`hash_min_nodes` 0 by default; `v1` gains a null `proof`; `v2` created with the hash settings) | d11 |
| ADR-0017 d11 (`Config` refuses hash proof under a prompt that does not tell the proof) | lapsed: there is no prompt (ADR-0017's amendment of 2026-12-14) |
| ADR-0017 Amends line on ADR-0016 d2 and d4 | lapsed with ADR-0016 d2; d4 settled, as above |
| ADR-0017 Builds on ADR-0009 (hash rows belong to a build and are published with it) | d11, with ADR-0040 d5 |
| ADR-0017 invariants (every pair judged; no excluded match; at most 3 hash pairs a diff function; `hash_min_nodes = 0` gives v1's output; `p4` differs from `p1` only for proven pairs) | this ADR's invariants, with the cap named as `hash_max_pairs`; "every pair is judged" and the `p4` invariant lapsed (amendment of 2026-12-14) |
| ADR-0017 amendment 2026-12-14 (the judge-free path is taken; whether a proven copy is worth acting on is the caller's decision) | ADR-0035, decision 4 |
| ADR-0017 amendment 2026-12-14 (the cap bounds findings, not judge calls) | d8 |

## References

- [Real search](../../experiments/logs/2026-12-02-fragment-real-search.md) and
  [the real set](../../experiments/logs/2026-12-02-fragment-real-set.md): the run that
  removed windows; [judged run](../../experiments/logs/2026-11-25-fragment-judged.md) and
  [built check](../../experiments/logs/2026-11-25-fragment-built-check.md), the earlier
  fragment runs.
- [Yield and cost](../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md): the
  pre-registered run that chose runs over whole units, the floor and the cap;
  [hash match](../../experiments/logs/2026-11-29-fragment-hash-match.md), the first
  offline measurement, which chose the run length among those it compared; [the floor search](../../experiments/logs/2026-12-03-phase1-floor-search.md)
  and [the floor's judged run](../../experiments/logs/2026-12-03-phase1-floor-judged.md),
  which found the copies the statement floor drops.
- [Configuration reference](../reference/configuration.md#versions): each shipped config's
  `hash_min_nodes` and `hash_max_pairs`, with their logs.
- [Pipeline reference](../reference/diff-check-pipeline.md): stages 2, 4 and 5 as built,
  `RUN_LENGTH`, and the findings schema.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): F2, F4, F10,
  and "Proven copy".
