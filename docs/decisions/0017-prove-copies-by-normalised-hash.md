---
kind: decision
date: 2026-12-03
status: superseded
---

# ADR-0017: An equal normalised hash of a statement run proves a copy, pairs it whatever its cosine, and is told to the judge

- **Status:** Superseded by [ADR-0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md) (2026-12-20). Accepted (2026-12-04). Written under autopilot in session S3 of the hash-proof
  effort, before any product code, and accepted by the user at the effort's review, with the
  bucket pick (decision 6) and the proof form in the verdict-cache key
  ([pipeline reference](../reference/diff-check-pipeline.md), stage 7) made under autopilot.
  Sessions S4 to S8 built it, off by default; `config/v2.toml` turns it on and is the
  configuration `scripts/review.py` runs. The text accepted is the one revised at PR #43's
  review (decisions 6, 8, 10 and 11), before the ADR reached `main`. Amended 2026-12-14.
- **Date:** 2026-12-03
- **Amends:** [ADR-0016](./0016-no-statement-windows.md), decision 2: a proven pair meets the
  delivery rule's embedding condition without a cosine. Decision 4, which left exact
  normalised matching open for its own ADR, is settled here.
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): no new stage;
  hash pairs join in `search`, and the lookup goes through the `Store` port.
  [ADR-0009](./0009-vector-cache-and-build-scoped-index.md): the hash rows belong to an index
  build and are published with it. [ADR-0010](./0010-judge-filters-invoking-llm-decides.md):
  the judge still filters every pair and the verdict set is unchanged.
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md): both measurements
  used public targets only, through `experiments/llm.py`.
  [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md): the sweep is left as it
  is; its judge-free path still waits.

## Context

Short copies are lost twice. Spec F4 never indexes a function under about 5 statements, and
`p1` calls most of the short copies it does see `intentional`, too small to share: lowering
the floor to 4 found 29 of `fragments-real-v1`'s 34 dropped copies, but `p1` made only 2 of the
14 worth acting on actionable
([the judged run](../../experiments/logs/2026-12-03-phase1-floor-judged.md)). Prompt wording
alone moved such copies to `not_similar`, not to actionable
([`p3`](../../experiments/logs/2026-12-02-judge-prompt-p3.md)). An equal hash of normalised
tokens proves copying, needs no vector, and is a fact the judge can be given. It does not
prove a copy is worth fixing: 67 of the set's 162 hash-equal duplications are labelled not
worth acting on.

Two measurements were pre-registered (question, rule and frozen script hashes committed before
each run) and both passed:

- **Yield and cost**
  ([log](../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md); no model call).
  Whole units and runs of 4 statements were each hashed at floors of 20, 30 and 40 named
  nodes. The rule: at least 10 of the 14 worth copies reached, and under 1.0 hash pairs a
  patch on each of typeorm, mikro-orm and ionic-framework, counted as the judge would get
  them. Whole units reach at most 9 of the 14 (floor 20) and fail. Runs at floor 30 reach 12,
  at 0.242, 0.063 and 0.089 pairs a patch; floor 40 reaches 4. Over all 162 duplications, runs
  at 30 reach 112, whole units at 20 reach 52. The yield of runs is by construction on this
  set, which was harvested by equal runs; what the run shows is that their cost is bearable
  and that a unit hash misses most of typeorm's short copies. The costly reading is
  typeorm's own functions read as if newly added: 0.738 other functions a function by run at
  floor 30 (95th percentile 3, at most 9), from buckets of up to 41 functions, code the plant
  and control patches do not reach.
- **The judge told the proof**
  ([log](../../experiments/logs/2026-12-03-judge-prompt-hash-proof.md); 660 calls). On the 97
  proven held-out duplications (58 worth, 39 not), paired, 3 calls a pair, majority verdict:
  `p1` told the proof with `not_similar` ruled out for a verbatim copy (`told_strict`) made 30
  of the 58 worth pairs actionable against `p1`'s 17 (95% interval of the difference 0.104 to
  0.333), and 1 more of the 39 not worth, at the bar. Told with `not_similar` allowed it was
  inconclusive (22 against 17). Half the worth copies are still set aside as `intentional`.

## Decision

In the context of stages 2 to 8 of the diff check, facing short copies that the statement
floor never indexes and that the judge sets aside as small, we decided for **hashing every run
of 4 statements over 30 named nodes, pairing equal runs whatever their cosine within a cap,
and telling the judge what the hash proved** (and against whole-unit hashes, a lower or higher
floor, and a judge-free path) to reach copies the cosine path cannot, at a bounded cost in
judge calls, accepting that a proven copy is still judged and may still be set aside.

1. **Scope: runs within units.** The unit of a hash is a run of 4 consecutive statements
   (stride 1) cut from the flat statements of every function and of every sub-block, so code
   in a callback has runs too. A function of exactly 4 statements is one run; a function of
   fewer has none (issue #25's within-file form stays out). Whole-unit hashes are not built:
   they reached 9 of the 14 worth copies, under the bar of 10. A run belongs to the function it
   sits in, and a hash pair is always a pair of the two enclosing functions, with the runs'
   lines as its matched ranges.
2. **Runs are not windows.** ADR-0016 removed embedded statement windows, which took one width
   at a fixed stride, were scored by cosine against a threshold, and multiplied the vector
   index. A run is hashed, not embedded: it has no vector, no score and no threshold, and two
   runs pair only when their normalised tokens are equal. It is not an index level, and is
   never judged or reported itself.
3. **The floor: 30 named nodes, on both runs of a pair.** Size is the sum of the named nodes
   of the run's statements (`named_nodes`). The rule took the highest floor that met both its
   halves, since cost falls as the floor rises: 30. Floor 40 reached 4 of the 14 worth copies;
   20 reached all 14 and passed too. Spec F4's statement floor stays for the cosine
   path. A function under F4's floor with a run over 30 nodes is kept as a hash-only unit: it
   is stored whole, so the judge and stage 8 see its code, but it has no vector, and the
   cosine path skips it.
4. **The hash, and verbatim against renamed.** A run's fingerprint is `code_fingerprint` of
   its normalised tokens (identifiers numbered by first use within the run, literals by type,
   comments and layout dropped). A proof is **verbatim** when the two runs' raw token texts
   are equal too, else **renamed**. A second hash over raw token text records the difference;
   `verdict_key` cannot, as it includes layout and comments.
5. **Pairs.** In `search`, a diff function's run whose fingerprint equals an indexed run's, or
   another diff function's, pairs the two functions whatever their cosine. Hash pairs follow
   the cosine path's rules: no run of a unit or function in `DiffUnits.excluded`, so a renamed
   or moved function never pairs with its own past; no pair of two diff functions in the same
   file whose lines overlap. Runs may pair across levels (a sub-block's run with a function's),
   since a run's enclosing unit is only where it sits; the pair is always function to
   function. Equal runs between the same two functions merge into one pair. A hash pair and a
   cosine pair of the same two units merge into one pair, proven.
6. **The cap.** Per diff function, one pair per bucket (the functions whose runs share one
   fingerprint): an indexed function before another function of the same diff, then the
   function in the same module, then the one sharing the most directories, then by path.
   Indexed first, because a diff that adds two copies of an existing function would
   otherwise pair the copies with each other (in one file, each is the other's nearest) and
   never name the original that both should reuse; this happened in the first timed run on
   hono. Then at most **3** hash pairs made for each diff function, largest run
   first. A diff function can also be the match of other diff functions' pairs, so it can be
   in more than 3; judge calls stay bounded by 3 times the number of diff functions. 3 was chosen
   from the yield run's readings over 5 and 10: no cap of 3, 5 or 10 cut a right pair on
   any of the 314 patches; 3 changed only typeorm's mean (0.242 to 0.231 a patch), and 5
   and 10 changed nothing; the reading that does bind is typeorm's own functions read as new, whose 95th percentile is 3 and whose maximum is 9. So 3 leaves the
   usual diff untouched and bounds the mirrored-code tail to 3 judge calls a function, where
   judge calls are the check's time (N2). The finding records the size of the bucket it was
   taken from.
7. **Old copies are not re-flagged.** A `modified` function whose base version already had the
   same hash match is not paired by hash: the copy was already there, and comparing the base
   version's fingerprints is cheap.
8. **What the judge is told: the judge test's `told_strict` request, as prompt `p4`.** `p4`'s system text is
   `p1`'s byte for byte, so cosine pairs are judged as before. For a proven pair the request
   asks for no ranges (they are the proof's), and puts one proof line, from the templates the
   judge test froze, between the ranges line and the units. The line names one region: the
   stretch of equal runs at one line offset, each overlapping one before it, that holds the
   largest run, never the code between two separate equal runs; its form is that stretch's.
   A verbatim proof rules out `not_similar`, in the request's allowed verdicts and in the
   answer schema; a renamed proof
   keeps all four verdicts, since an equal normalised hash also covers code of the same shape
   and different content. The proof line also says size alone is no reason for
   `intentional`. The spec's stage 7 gives the wording. The templates are the constants
   `TOLD_VERBATIM`, `TOLD_RENAMED` and `STRICT_VERBATIM` of `experiments/hash_proof_judge.py`
   as the judge test froze it (SHA-256 `a33b4cf1…a378`, in that log's Arms); as UTF-8 text
   their SHA-256 hashes are `1a9635cc861431f2443efa27f1bb4df7cc76a22899247122b5933ff112eccba3`,
   `6bce82283b7b2ae6e5ea838bdd2633e1ae8c0e326575383c5c9716597ebcbd5f` and
   `0fb547a7d4dce599d8825c0190d5804d4a152ee271863449373f69425e4f6328`. `p4`'s templates must
   hash the same. (The log meant to list these hashes, but its list repeats the file hashes
   instead, from the pre-registration commit on; they were computed here from the frozen
   script.)
9. **Findings and delivery.** A finding carries `proof` (`null`, or the form and the bucket
   size), `scores.embedding_cosine` becomes `null` for a pair with a hash-only unit, and a
   proven pair's `matched_ranges_source` is `"proof"`. Stage 6 does not run on a proven pair.
   The delivery rule takes the proof in place of the score conditions; its other conditions
   are unchanged. When findings merge, a proven pair is preferred, then the widest, then the
   highest cosine.
10. **Suppression.** A proven pair's suppression entry is keyed on both units' fingerprints,
    as any pair's is, so it survives a move or rename (F10). Only when the two fingerprints
    are equal (two whole copies) is it keyed on both units' location ids instead, so one
    entry does not cover every whole copy in the bucket; that entry does not survive a move
    or rename. Proven pairs have no drift check: the equal hash
    is checked again on every run, and the `suppressions` vector columns become nullable.
11. **Rollout.** `Config.hash_min_nodes` is 0 (off) by default, so `config/v1.toml` keeps every
    finding's value and gains only a `proof` key that is `null`. `config/v2.toml` is created
    once, with the hash setting, the cap and `prompt_version = "p4"` together, and no config
    version holds hash pairs judged by an untold `p1`: `Config` refuses `hash_min_nodes`
    above 0 with a prompt version that does not tell the proof.

### Alternatives considered

- **Whole-unit hashes.** The smaller build, but they reached 9 of the 14 worth copies (21 of
  the 34 drops, 52 of 162 duplications): a unit hash takes in the signature, and typeorm's
  short copies are mostly equal runs inside unequal functions.
- **A floor of 20 named nodes.** Reaches all 14, at a little more cost (0.253 a patch on
  typeorm) and 0.937 others a function on typeorm's own code; the rule picked the highest
  floor that passed. A lower floor can be asked for again from phase-1 logs.
- **Told, with `not_similar` allowed for every pair** (the backlog's revised proposal). Its
  gain was inconclusive: told of a verbatim copy, the judge gained 3 worth pairs and lost 3.
- **A judge-free path** (report a proven copy without asking). The judge test found half the
  worth copies still set aside, and 39 not-worth proven copies exist on 97 pairs: a proof of
  copying is not a proof of worth (N1).
- **No total cap, one pair per bucket only.** Does not bound a long diff function whose runs
  fall in many buckets.

## Consequences

- **Positive:** short copies under F4 reach the judge, and verbatim and renamed copies are
  judged with the fact in hand. A lookup costs little; the cost is judge calls, bounded per
  diff function. Hash pairs need no vector, so they cost no embedding.
- **Negative / accepted trade-offs:** the store gains a hashes table and hash-only units
  (schema 5), and the store requires `StatementNode.nodes` on every statement it publishes
  (the model type still allows `None`; see the backlog). The finding object changes for
  every reader (`proof`, a nullable cosine, a new ranges source). The yield is measured only
  on a set harvested by equal runs, and the judge's gain on one labeller's labels with a
  partial audit; the proof-line wording was written on 20 development pairs. Half the worth
  proven copies are still set aside as `intentional`. Copies differing by an insert or a
  delete are left to the cosine path.
- **Invariants this protects:** every pair is judged; a hash pair never matches an excluded
  id; at most 3 hash pairs made for each diff function (it can also be the match of other
  diff functions' pairs, judge calls staying bounded by 3 times the number of diff functions); with
  `hash_min_nodes = 0` the check's output is v1's, plus a `null` `proof`; `p4` differs from `p1` only in a proven pair's
  request.

## References

- [Yield and cost](../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md) and
  [the judge test](../../experiments/logs/2026-12-03-judge-prompt-hash-proof.md), the two
  pre-registered runs.
- [The floor search](../../experiments/logs/2026-12-03-phase1-floor-search.md) and
  [the judged run](../../experiments/logs/2026-12-03-phase1-floor-judged.md), which found the
  dropped copies; [hash match](../../experiments/logs/2026-11-29-fragment-hash-match.md), the
  first offline measurement.
- [The spec](../specifications/toki-diff-driven-similar-function-detection.md): F2, F4,
  F10, stages 2, 4, 5, 7 and 8, the delivery rule and the finding object.
- Backlog, "Prove copies by normalised hash before the judge".

## Amendment, 2026-12-14

[ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) removes the judge. Decisions 1 to 7 and 10 stand: runs are hashed and paired as they
say, and a proven pair is still found whatever its cosine. What changes:

- **Decision 8 lapses.** No judge is told the proof; `p4`'s templates are no longer sent.
- **Decision 9 loses the delivery rule.** A finding still carries `proof` (its form and
  bucket), `scores.embedding_cosine` is still `null` for a pair with a hash-only unit, and
  a proven finding's lines are still its proof's; when findings merge, a proven pair still
  comes first. There is no delivery rule for the proof to stand in for.
- **Decision 11 loses its refusal.** `Config` no longer refuses hash proof under a prompt
  that does not tell the proof, as there is no prompt.
- **The judge-free path is taken.** This ADR rejected it because a proof shows copying, not
  that the copy is worth acting on (39 of the 97 proven pairs were not). That still holds;
  whether a proven copy is worth acting on is now the caller's decision, made with the
  repository at hand and the user's yes.
- **Invariants.** "Every pair is judged" lapses. The cap of 3 hash pairs made for each diff
  function now bounds findings, not judge calls.
