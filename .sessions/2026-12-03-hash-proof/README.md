# Hash proof: prove copies by normalised hash before the judge — working memory

Seeded 2026-12-03 at the end of the small-functions effort (PR #40, merged at `0e2f9eb`), at the
user's request to plan hash proof after a `/clear`. S0 (analysis and planning) was written
2026-12-03 and waits for the user's approval of `spec.md` and `plan.md`.

**Setup:** Committed: this folder is committed at `.sessions/2026-12-03-hash-proof/` (moved
from `.scratchpad/` on 2026-12-03 so the plan can be reviewed in a pull request, D10); one
branch per session, each cut from `main` once the plan's pull request is merged. It carries the work
across context clears. Workflow: the `multi-session` skill. Autopilot: not yet decided (S0's
approval decides).

The user resumes with: **"Read .sessions/2026-12-03-hash-proof/README.md and start the next session."**

## Files

- `spec.md` — what must be true when the work is done (A1–A9).
- `plan.md` — sessions S1–S6, the Design section, status, and where to clear context.
- `findings.md` — what S0 found (F1–F15), with file:line references.
- `decisions.md` — questions for the user (D1–D9) and their answers.
- `log.md` — one entry per session.
- `docs.md` — the docs ledger; close-out works from it.

## The problem, in plain terms

F4 (spec) skips functions under about 5 statements, and the judge's prompt `p1` asks for "real
and substantial" logic, so short copies are lost twice: never indexed, or judged `intentional`
as "too small to share". Lowering the floor to 4 found 29 of 34 dropped copies but `p1` called
12 of the 14 worth-fixing ones `intentional`, so floor 4 was not adopted. An equal normalised
hash proves copying without a cosine or a judge, can reach short code cheaply, and gives the
judge a fact to work from. It does not prove a copy is worth fixing.

## Start from

- `docs/backlog.md`, "Prove copies by normalised hash before the judge" (steps 1–4, trigger met
  2026-12-03; the corrected proposal: `not_similar` stays for every pair; the judge is told what
  the hash proved; size alone is no reason for `intentional` on a proven copy), its
  "Before building hash proof" list (parser node-count cost, store schema, runs over
  sub-blocks, the floor runners' reuse list), and the issue #25 entry (within-file form).
- `docs/records/2026/2026-12-03-copies-in-small-functions.md` and its two logs
  (`experiments/logs/2026-12-03-phase1-floor-search.md`, `-floor-judged.md`): worth by form
  and named nodes (verbatim 20–39 nodes 0.61, 40–59 0.75, 60+ 1.00; renamed 0.29, 0.59,
  0.92), and the PR #40 review's caution: size is related to worth but does not decide it;
  "`p1` is wrong about short copies" is likely, not settled.
- `experiments/logs/2026-11-29-fragment-hash-match.md` and `experiments/hash_match.py`: runs of
  4 flat statements with ≥ 20 named nodes catch 91% (partial-v1) and 94.5% (fragments-v1) of
  plants, no control hit, 0.425 other pairs a patch; collision evidence mostly hono's mirrors.
- `model/fingerprint.py` (`code_fingerprint`, read today only by suppression and the verdict
  cache), `stages/prepare.py` (F4 and normalising), ADR-0016 (leaves exact normalised matching
  open), ADR-0014 (what may be sent to a model), the `p2`/`p3` judge-prompt logs (wording alone
  moved short copies from `intentional` to `not_similar`, not to actionable).

## What S0 must settle (as questions in `decisions.md`, with recommendations)

- Scope: units only, statement runs too, or the within-file form for issue #25 first.
- The size floor for a hash match (statement count, named nodes, or both) and whether F4's
  floor changes for hash matches only.
- What a hash match does in the pipeline: a pair reported whatever its cosine; what the judge
  is told; whether verbatim and renamed copies are treated differently.
- How to measure it without the set grading itself: a held-out set not harvested by hash, or
  real misses; collisions on a larger, messier repository against a rule written first;
  commit questions and script hashes before runs (the backlog asks for it).
- The spec change (F4, stage 2/4 text) and the ADR, before product code.
