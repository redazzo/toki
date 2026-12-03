# Plan

8 sessions after S0. Clear context between them (marked ✂). Each session is one branch,
sized by `simple-session`, "Check the size". Revised 2026-12-03 after the plan review (PR #41):
scope is now settled by S1, S1 measures yield and cost rather than precision, S2 is paired, and
the build is split into five sessions and covers the stages the first draft missed (H17–H24).

Order: measure before building (H1, H4, H16, H21: the evidence is thin, self-graded and may
miss the motivating copies). Then decide in docs: the spec and ADR come before product code
(ADR-0016 decision 4). Then build from storage up (prepare, store, search, findings and
delivery, judge), so each session's tests can use the last. `config/v2.toml` comes last, so
`main` never holds an untested configuration (H24).

S3 is a gate. If S1 or S2 fails its rule, or S2 is inconclusive, S3 writes a stop record and
backlog entry instead of the spec change and ADR, and S4–S8 are `skipped`.

Status values: `todo`, `in progress`, `done`, `skipped`.

## Design

- **Style:** pipes and filters, unchanged. No new stage. Hash pairs join in `search` (stage
  4), which already makes pairs from two sources (index top-k, and diff to diff). The lookup
  goes through the `Store` port, and the sqlite adapter implements it.
- **Spans:** one span model serves both scopes. A whole unit is the run of all its
  statements, so D1 changes only which spans are hashed, not the storage or the search.
- **Modules touched:**
  - `model/fingerprint.py`: a raw-token hash beside `code_fingerprint`; a span hash helper.
  - `stages/prepare.py`: normalise and hash every unit and span first, then filter. Sub-floor
    units with a span over `hash_min_nodes` are kept as hash-only (no vector). Fixes H14.
  - `model/config.py`: `hash_min_nodes` (0 = off), the D11 cap. Defaults off; no new config
    file until S8.
  - `ports/store.py`: `spans_by_fingerprint`.
  - `adapters/sqlite_store.py`: a hashes table (D9), schema 5, `StatementNode.nodes`
    required, nullable `suppressions` vectors (D12).
  - `pipeline.py`: `index` and `check` route hash-only units past `embed` (H18).
  - `stages/embed.py`, `stages/search.py`: skip vectorless units for cosine; hash pairs that
    honour `excluded`, the overlap rule, levels and the cap (H17, H21); the base comparison
    for modified units (D13).
  - `model/findings.py`: `Pair.proof`, `Finding.proof`, optional `embedding_cosine` (D7),
    the bucket size (D11).
  - `stages/suppress.py`: proven pairs keyed with location ids, no drift (D12).
  - `stages/merge_emit.py`: the delivery rule; the tie-break.
  - `adapters/claude_judge.py`: `p4` = `p1`'s system text with a proof line in
    `request_text`; ranges not asked for proven pairs (H20).
  - `config/v2.toml` (S8); `tests/fakes/store.py`.
- **Reused:**
  - `code_fingerprint` and `prepare`'s normaliser.
  - `named_nodes` and the parser's node counts (H12).
  - The sweep's node floor `sweep_copy_nodes = 20` (H11).
  - `Pair.matched_ranges`, which carries a run's lines.
  - For S1: `experiments/hash_match.py`, `statement_runs.py` and `fragment_harvest.py`.
  - For S2: `floor_judged`'s judging loop, `majority` and the Wilson summary.
  - `experiments/llm.py`, which both S2 arms go through.
- **New:**
  - one port method and one table, since nothing looks spans up by content today;
  - one `proof` field, since no field records why a pair exists;
  - one raw-token hash, since `verdict_key` includes layout and comments (H6).
- **Boundaries and constraints at risk:**
  - N1: proven pairs skip the cosine bar, so S2's paired rule guards precision.
  - N2: judge calls are the cost, not lookups (H21), so the D11 cap and A11 measure it.
  - N4: one new config version, made once, in S8.
  - N6: a lookup failure fails open.
  - ADR-0016: a new ADR that sets runs apart from windows, not a reversal.
  - ADR-0014: S1–S2 use public targets only, through `llm.py`.
  - The finding object is a contract (H23); the spec's finding object is amended in S3.
  - `search` stays on `model/` and `ports/`.

---

## S0 — Analysis and planning — `in progress`

Findings H1–H26, spec A1–A13, decisions D1–D14. Reviewed in PR #41 (closed unmerged; the
review is folded in here). Setup: local again (D10).

## S1 — Yield and cost of unit and run hashes (H1, H4, H5, H13, H16, H21, H25; A1) — `todo`

Branch: `test/hash-proof-yield`
Needs: none

Ask D2, D4, D5 first.

1. Verify H4, H5 and H16. Read `experiments/hash_match.py`, its log, `fragment_harvest.py`
   and `experiments/README.md`.
2. `hash_match` v2, with these arms:
   - a unit arm: units of any statement count, spec F4 floors off;
   - a run arm: run4 within units, plus runs over sub-blocks.
   Node floors are swept at 20/30/40. Each pair records its location, its form
   (`verbatim`/`renamed`) and a mirror mark. `is_limit` is fixed if it is touched (H26).
3. **Pre-registration commit:** the log entry's question, D4's rule with its bound, and the
   frozen script hashes, committed before any run.
4. Run, measuring:
   - each arm's reach on the 34 spec-F4 drops and the 14 worth copies, saying the run arm's
     reach is by construction (H1);
   - hash pairs a patch on the D5 repositories, mirrors in;
   - the spread of bucket sizes, and pairs after a one-per-bucket cap;
   - pairs a hash lookup would make against `excluded` ids, to size H17;
   - what `named_nodes` leaves out (H25).
5. **Results commit:** counts, the rule's outcome, and the arm and floor it picks for D1 and
   D2. Add the `experiments/README.md` rows to `docs.md`.
6. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S2 — Judge test: p1 against p1 told the proof, paired (H2, H3, H10, H22, H24; A1) — `todo`

Branch: `test/hash-proof-judge`
Needs: S1

Ask D3, D6, D8 first.

1. Verify H10 and H22. Read `adapters/claude_judge.py`, `experiments/floor_judged.py`,
   `llm.py` and `docs/backlog.md:263-273`.
2. Arms, all sent through `llm.py` with the same model, calls and parsing:
   - `p1`;
   - `p1` told, with `not_similar` allowed;
   - `p1` told, with `not_similar` ruled out for verbatim (D8).
   The system text is `p1`'s in every arm; only the request differs (D3).
3. Pairs: fragments-real-v1's held-out two thirds (D6), 3 calls a pair, majority verdict.
   Report the whole-unit slice apart.
4. **Pre-registration commit:** the question, D4's paired rule, what counts as inconclusive,
   and the hashes of the scripts and of the request templates (S8's `p4` is checked against
   them).
5. Run, then the **results commit**: paired counts, the interval, the arm the rule picks.
   Pick up the shared judging loop and `majority` (H26).
6. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S3 — Decide: spec change and ADR-0017, or a stop record (A13) — `todo`

Branch: `docs/hash-proof-adr`
Needs: S1, S2

Ask D7, D11, D12, D13, D14 first. Record D1 from S1's result.

1. If S1 and S2 both passed:
   - amend the spec: F4, F10, stages 2, 4, 5 and 7, the delivery rule, the finding object
     (`proof`, nullable cosine, bucket size) and the proven-copy term;
   - write ADR-0017, covering the scope (D1) and how runs differ from ADR-0016's windows, the
     floor, verbatim against renamed, what the judge is told (D3, D8), the cap,
     `excluded`/levels and the base comparison;
   - update the backlog entry, including what H26 leaves there.
2. If either failed or S2 was inconclusive: write a record of why, update the backlog entry
   with a new trigger, mark S4–S8 `skipped`, and go to close-out.
3. Docs lint and `scripts/check`; propose commit and PR. This branch is docs only.

✂ **Clear context.**

## S4 — Prepare: hash every span, then filter (H6, H7, H14; A3) — `todo`

Branch: `feat/hash-proof-prepare`
Needs: S3

1. Verify H7 still holds.
2. `model/fingerprint.py`: the raw-token hash and the span hash helper.
3. `prepare`: normalise and hash first, then filter. Sub-floor units with a span over
   `hash_min_nodes` are marked hash-only. `Config.hash_min_nodes` and the cap, off by default.
   Fix H14.
4. Pipeline reference (prepare) and `configuration.md` (the new fields, off).
5. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S5 — Store and index: hash table, schema 5, hash-only units (H7, H12, H18; A9, A12) — `todo`

Branch: `feat/hash-proof-store`
Needs: S4

Ask D9 first.

1. Store schema 5: the hashes table, `spans_by_fingerprint`, `StatementNode.nodes` required,
   nullable `suppressions` vectors. Update the fake store too.
2. `pipeline.index` persists hash-only units and their spans without vectors. `embed` skips
   them.
3. The sweep test (A12). Measure the store's size cost (D9).
4. Pipeline reference (index, store).
5. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S6 — Hash pairs in search (H17, H20, H21; A2, A4, A5, A8 base rule, A11) — `todo`

Branch: `feat/hash-proof-search`
Needs: S5

1. `search`: look up equal fingerprints for each diff span over the floor, against the index
   and the other diff spans. Honour `excluded`, the overlap rule and D14's levels; apply the
   D11 cap; drop pairs that the base version already had (D13). Skip vectorless units for
   cosine. Merge hash pairs with cosine pairs of the same units.
2. `pipeline.check` routes hash-only diff units past `embed`. Add a fail-open test with a
   raising fake store.
3. Timed `yotadiff check` on hono with a test config (A11). Pipeline reference (search).
4. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S7 — Proof in findings, suppression, delivery (H8, H9, H19, H23; A6, A8, A9, A10) — `todo`

Branch: `feat/hash-proof-findings`
Needs: S6

1. `Pair.proof` and `Finding.proof`, the bucket size, and optional `embedding_cosine` (D7);
   the merge tie-break.
2. `suppress`: proven pairs keyed with location ids, no drift (D12).
3. Delivery rule: the proof stands in for the score condition.
4. The v1 golden comparison (A10). Check `scripts/review.py`, and note the plugin as a
   reader of the new key.
5. Pipeline reference (findings JSON, delivery).
6. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**

## S8 — Tell the judge, config v2, close-out (H10, H24; A7, A13) — `todo`

Branch: `feat/hash-proof-judge`
Needs: S7

1. Prompt `p4`: `p1`'s system text byte for byte, plus S2's chosen request wording. Check the
   template hash against S2's log. `request_text` adds the proof line and skips asking for
   ranges on proven pairs. Allowed verdicts follow D8.
2. `config/v2.toml`, created here only: `hash_min_nodes`, the cap and `prompt_version = "p4"`.
   The verdict cache keys on it.
3. Pipeline and configuration docs. Then close-out from `docs.md` (record, backlog, ADR
   status, spec), and ask before deleting the folder.
4. `scripts/check` and the review; propose commit and PR.

✂ **Clear context.**
