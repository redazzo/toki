# Spec — Hash proof: prove copies by normalised hash before the judge

Drafted 2026-12-03 (S0), revised the same day after the plan review (PR #41). Agreed when the
user approves S0. "F4", "F10" and the like are the spec's requirements; H1, H2, … are this
folder's findings.

## Problem

Short copies are lost twice: spec F4 never indexes functions under about 5 statements, and
`p1` calls the ones it sees `intentional` as "too small to share" (H2, H3). An equal normalised
hash proves copying without a cosine or a judge, reaches short code cheaply, and gives the
judge a fact to work from. It does not prove a copy is worth fixing, so the judge still
decides, and precision stays with the judge (N1).

## Scope

- Measure first, with the question, rule and script hashes committed before each run:
  - S1: yield and cost. How many of the motivating copies a unit hash and a run hash each
    reach, and what they cost in judge calls on larger public repositories, mirrors counted in.
  - S2: whether the judge told the proof separates worth from not-worth better than `p1`.
  - Building waits on both (S3). S3 also settles the scope (units or runs, D1) by S1's rule.
- Spans of any statement count, above a named-node floor, are hashed into the index: whole
  units, or statement runs within units, as D1 settles. Spec F4's statement floor stays for
  the cosine path.
- In `search`, a diff span whose hash equals an indexed span's (or another diff span's) is a
  pair whatever its cosine, within a cap per diff unit (D11). Each pair carries its proof,
  `verbatim` or `renamed`, and its matched ranges.
- The judge is told what the hash proved. Whether `not_similar` stays allowed for a verbatim
  copy is tested in S2 (D8); size alone is no reason for `intentional` on a proven copy.
- The delivery rule takes the proof in place of the embedding-score condition.
- Spec text (F4, F10, stages 2, 4, 5, 7, the delivery rule, the finding object) and an ADR,
  before product code.

## Not in scope

- The within-file form for issue #25 (the backlog's option (b) stands until a second miss).
- A judge-free path, and any change to the sweep's output.
- Copies that differ by an insert or delete: the cosine path keeps those.
- The backlog items H26 leaves there.

## Acceptance criteria

- **A1** — Before any product code, S1 and S2 are logged under `experiments/logs/`. Each has
  its question, rule and frozen script hashes in a commit made before the run, and passes its
  rule. An inconclusive S2 counts as a fail at the gate. _Check:_ the pre-registration commit
  comes before the results commit in each session's history; the log's hashes match the scripts.
- **A2** — When a diff span's normalised hash equals an indexed span's and both have at least
  `hash_min_nodes` named nodes, `search` emits the pair, whatever its cosine and statement
  count. _Check:_ `tests/test_search.py`.
- **A3** — A span under `hash_min_nodes` never pairs by hash. _Check:_ `tests/test_search.py`.
- **A4** — Hash pairs follow the cosine path's rules: no pair with an id in
  `DiffUnits.excluded` (a unit's own base version), the same-file overlap rule, and the level
  rule D14 settles. _Check:_ `tests/test_search.py` (rename and move cases).
- **A5** — A diff unit gets at most the D11 cap of hash pairs. _Check:_ `tests/test_search.py`
  with a large bucket.
- **A6** — Each hash pair carries `proof` (`verbatim` when the raw tokens are equal, `renamed`
  otherwise) and its matched ranges. The finding JSON shows `proof`, and the spec's finding
  object documents it. _Check:_ `tests/test_merge_emit.py`; the spec diff.
- **A7** — The judge's request for a proven pair states the proof and does not ask for ranges.
  Allowed verdicts follow D8. `p4`'s system text is `p1`'s, byte for byte. _Check:_
  `tests/test_claude_judge.py`.
- **A8** — The delivery rule treats a proven pair as meeting the embedding-score condition; the
  other conditions are unchanged. A `modified` unit whose base version already had the same
  match is not flagged (D13). _Check:_ `tests/test_merge_emit.py`, `tests/test_search.py`.
- **A9** — Hash-only units have no vector, and no stage fails on that: `embed` and `search`
  skip them for cosine, and `suppress` handles proven pairs without drift vectors (D12).
  _Check:_ `tests/test_suppress.py`, `tests/test_embed.py`.
- **A10** — With hash proof off (`config/v1.toml`), every field of every finding keeps its
  value; the only change is a `proof` key that is `null`. _Check:_ the existing suite, plus a
  golden comparison under v1.
- **A11** — `yotadiff check` on hono with hash proof on stays inside the N2 time budget, judge
  calls included, and a failing hash lookup fails open (N6). _Check:_ a timed run noted in the
  record; a test with a raising fake store.
- **A12** — Hash-only units in the store leave `yotadiff sweep`'s output unchanged. _Check:_
  `tests/test_sweep_pipeline.py`.
- **A13** — The spec changes and a new ADR are merged before S4. `config/v2.toml` first
  appears in S8, with the hash setting and `p4` together. _Check:_ `docs/decisions/0017-*.md`
  accepted; the spec diff; `git log -- config/v2.toml`.

## Terms

- **Proven copy:** a pair of spans (whole units, or runs within units) with the same
  normalised hash, both over the hash node floor. `verbatim` when their raw token text is also
  equal, else `renamed`. _Avoid:_ "exact match" (ambiguous between the two).
