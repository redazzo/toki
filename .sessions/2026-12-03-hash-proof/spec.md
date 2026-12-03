# Spec — Hash proof: prove copies by normalised hash before the judge

Drafted 2026-12-03 (S0); agreed when the user approves S0.

## Problem

Short copies are lost twice: F4 never indexes functions under about 5 statements, and `p1`
calls the ones it sees `intentional` as "too small to share" (findings F2, F3). An equal
normalised hash proves copying without a cosine or a judge, reaches short code cheaply, and
gives the judge a fact to work from. It does not prove a copy is worth fixing, so the judge
still decides.

## Scope

- Measure first, against rules written before the runs: collisions and yield of unit hash
  matches on larger public repositories, and whether the judge told the fact separates worth
  from not-worth better than `p1` (S1, S2). Building waits on those results (S3).
- Units (functions and sub-blocks) of any statement count, above a named-node floor, are
  hashed into the index; F4's statement floor stays for the cosine path.
- In `search`, a diff unit with the same hash as an indexed unit (or another diff unit) is a
  pair whatever its cosine. Each such pair carries its proof: `verbatim` or `renamed`.
- The judge is told what the hash proved; `not_similar` stays a valid verdict for every pair;
  size alone is no reason for `intentional` on a proven copy.
- The delivery rule takes the proof in place of the embedding-score condition.
- Spec text (F4, stages 2, 4, 7, delivery rule) and an ADR, before product code.

## Not in scope

- Statement runs inside units, and runs over sub-blocks (backlog, with their trigger).
- The within-file form for issue #25 (backlog option (b) stands until a second miss).
- A judge-free path, and any change to the sweep's copy layer.
- Copies that differ by an insert or delete: the cosine path keeps those.

## Acceptance criteria

- **A1** — Before any product code, S1 and S2 are logged under `experiments/logs/` with the
  question, rule and script hashes written before the runs, and both pass their rules.
  _Check:_ the two log entries; the hashes match the scripts as run.
- **A2** — When a diff unit's normalised hash equals an indexed unit's and both have at least
  `hash_min_nodes` named nodes, `search` emits the pair, whatever its cosine and statement
  count. _Check:_ `tests/test_search.py`.
- **A3** — A unit under `hash_min_nodes` never pairs by hash. _Check:_ `tests/test_search.py`.
- **A4** — Each hash pair carries `proof` = `verbatim` (raw tokens equal) or `renamed`
  (equal only after normalising), and the finding JSON shows it. _Check:_
  `tests/test_merge_emit.py`.
- **A5** — The judge's request for a proven pair states the proof; `not_similar` remains an
  allowed verdict. _Check:_ `tests/test_claude_judge.py`.
- **A6** — The delivery rule treats a proven pair as meeting the embedding-score condition;
  the other conditions are unchanged. _Check:_ `tests/test_merge_emit.py`.
- **A7** — With hash proof off (config v1), output is unchanged. _Check:_ the existing suite
  passes unchanged under `config/v1.toml`.
- **A8** — `yotadiff check` on hono with hash proof on stays inside the N2 time budget, and a
  failing hash lookup fails open (N6). _Check:_ a timed run noted in the record; a test with a
  raising fake store.
- **A9** — The spec's F4, stage 2/4/7 text and delivery rule, and a new ADR, are merged before
  S4. _Check:_ `docs/decisions/0017-*.md` accepted; the spec diff.

## Terms

- **Proven copy:** a pair whose two units have the same normalised hash, both over the
  hash node floor. `verbatim` when their raw token text is also equal, else `renamed`.
  _Avoid:_ "exact match" (ambiguous between the two).
