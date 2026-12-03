# Plan

6 sessions after S0. Clear context between them (marked ✂). Each session is one branch
(or, on an assigned branch, one set of commits), sized by `simple-session`, "Check the size".
Order: measure before building (F1, F4: the evidence is thin and self-graded), then decide in
docs (spec and ADR before product code, ADR-0016 decision 4), then build from the storage up:
index, then search and delivery, then the judge, so each session's tests can use the last.
S3 is a gate: if S1 or S2 fails its rule, S3 writes a record and backlog entry instead of the
spec change and ADR, and S4–S6 are `skipped`.

Status values: `todo`, `in progress`, `done`, `skipped`.

## Design

- **Style:** pipes and filters, unchanged. No new stage: hash pairs join in `search` (stage 4),
  which already makes pairs from two sources (index top-k and diff-to-diff). The lookup goes
  through the `Store` port; the sqlite adapter implements it.
- **Modules touched:**
  `model/config.py` (`hash_min_nodes`, off by default; new `version`);
  `model/findings.py` (`Pair.proof`, `Finding.proof`; `Scores.embedding_cosine` optional if
  D7 says so); `model/fingerprint.py` (a raw-token hash beside `code_fingerprint`);
  `stages/prepare.py` (normalise and fingerprint every unit, then filter; keep sub-floor units
  over `hash_min_nodes` as hash-only); `ports/store.py` (`units_by_fingerprint`);
  `adapters/sqlite_store.py` (fingerprint column and index, schema 5, nodes required);
  `pipeline.py` (index persists hash-only units without vectors); `stages/search.py` (hash
  pairs); `stages/merge_emit.py` (delivery rule, tie-break); `adapters/claude_judge.py`
  (prompt `p4`, a proof line in `request_text`); `config/` (a v2 file); `tests/fakes/store.py`.
- **Reused:** `code_fingerprint` and `prepare`'s normaliser; `named_nodes` and the parser's
  node counts (F12); the sweep's node-floor precedent `sweep_copy_nodes = 20` (F11);
  `experiments/hash_match.py` and `statement_runs.py` for S1; `floor_judged`'s judging loop,
  blind sheet, majority and Wilson summary for S2; `experiments/llm.py` for S2's prompt variant.
- **New:** one port method and one store column (nothing looks units up by content today);
  one `proof` field (no existing field records why a pair exists); one raw-token hash
  (`verdict_key` includes layout and comments, F6).
- **Boundaries and constraints at risk:** N1 (precision first): proven pairs skip the cosine
  bar, so S1's collision rule and S2's judge rule guard it. N2 (time): one indexed lookup per
  diff unit; A8 measures it. N4: the new setting needs a new config version. N6: the lookup
  fails open like every stage error. ADR-0016: needs a new ADR (S3), not a reversal. ADR-0014:
  S1–S2 use public targets only; `llm.py` is the only code sender in experiments. Boundaries:
  `search` stays on `model/` and `ports/`.

---

## S0 — Analysis and planning — `in progress`

Findings F1–F15, spec A1–A9, decisions D1–D10. Setup: committed (D10); the plan is in review as a pull request.

## S1 — Measure unit hash matches: collisions and yield (F1, F4, F5, F13; A1) — `todo`

Branch: `test/hash-proof-collisions`
Needs: none

Ask D1, D2, D4, D5 first.

1. Verify F4/F5 (read `experiments/hash_match.py`, its log, `experiments/README.md`).
2. `hash_match` v2: a unit arm over units of any statement count (F4 floors off, node floor
   swept at 20/30/40), record each pair's location and form (`verbatim`/`renamed`), mark
   mirror trees.
3. Write the log entry's question and rule first (D4), with the frozen script hashes.
4. Run on the public targets in D5; write a seeded blind sheet of hash pairs for D6's labels.
5. Record counts, the rule's outcome and the node floor it picks. `experiments/README.md` rows
   in `docs.md`.
6. `scripts/check` and the review; propose commit and PR.

User involvement: labelling under D6 may pause here.

✂ **Clear context.**

## S2 — Judge test: p1 versus p1 told the proof (F2, F3, F10; A1) — `todo`

Branch: `test/hash-proof-judge`
Needs: S1

Ask D3, D6 first.

1. Verify F10 (read `adapters/claude_judge.py`, `experiments/floor_judged.py`, `llm.py`).
2. Write the question and rule first: on S1's labelled sheet (labels written before any judge
   run on them) and fragments-real-v1's unread held-out third, does the told variant make
   more worth pairs actionable without more not-worth ones (D4's shape)?
3. Build the variant's request text in `experiments/` and send it through `llm.py` (public
   targets only); freeze its text hash, so S6's `p4` can be checked against it.
4. Run, summarise with Wilson intervals, log.
5. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S3 — Decide: spec change and ADR-0017, or a stop record (A9) — `todo`

Branch: `docs/hash-proof-adr`
Needs: S1, S2

Ask D7, D8 first.

1. If S1 and S2 both passed: amend the spec (F4, stages 2, 4, 7, delivery rule, the proven-copy
   term) and write ADR-0017 (hash proof, its node floor, verbatim/renamed, what the judge is
   told); backlog entry updated.
2. If either failed: a record of why, backlog entry updated with a new trigger; mark S4–S6
   `skipped` and go to close-out.
3. Docs lint; `scripts/check`; propose commit and PR. Docs-only.

✂ **Clear context.**

## S4 — Index hash-only units (F6, F7, F12, F14; A3, A7) — `todo`

Branch: `feat/hash-proof-index`
Needs: S3

Ask D9 first.

1. Verify F7, F12 still hold.
2. `prepare`: normalise and fingerprint all units, then filter; sub-floor units over
   `hash_min_nodes` kept as hash-only. Raw-token hash in `model/fingerprint.py`. Fix F14.
3. Store: schema 5, fingerprint column and index, `units_by_fingerprint`, nodes required;
   fake store; `pipeline.index` persists hash-only units without vectors.
4. `Config.hash_min_nodes` (0 = off), config v2 file; `configuration.md`, pipeline reference.
5. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S5 — Hash pairs in search, proof, delivery (F8, F9; A2, A4, A6, A8) — `todo`

Branch: `feat/hash-proof-search`
Needs: S4

Ask D7 if still open.

1. `search`: for each diff unit over the floor, look up equal fingerprints (index and other
   diff units); add pairs with `proof`, merged with cosine pairs of the same units.
2. `Pair.proof`, `Finding.proof`; `Scores.embedding_cosine` per D7; merge tie-break.
3. Delivery rule: proof stands in for the score condition. Fail-open test with a raising fake.
4. Timed `yotadiff check` on hono (A8). Pipeline reference doc.
5. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S6 — Tell the judge the proof (F10; A5) — `todo`

Branch: `feat/hash-proof-judge`
Needs: S5

1. Prompt `p4` = `p1` plus S2's proof wording (check the text hash against S2's log);
   `request_text` adds the proof line for proven pairs; `not_similar` stays allowed.
2. Config v2 `prompt_version = "p4"`; verdict cache keyed on it.
3. Pipeline and configuration docs; then close-out from `docs.md` (record, backlog, ADR
   status, spec), and ask before deleting the folder.
4. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**
