# Log

## 2026-12-03 — S0: analysis and planning

- Three read-only agents covered the docs (backlog, record, floor and prompt logs, spec,
  ADR-0014/15/16), `experiments/` (hash_match, runners, datasets, pre-registration, llm.py)
  and the product code (fingerprint, prepare, store, search, judge, delivery, sweep).
  Findings H1–H15 (first written as F1–F15) in `findings.md`.
- Surprises: every copies set is hash-built (H1), so S1–S2 measure collisions and the judge,
  not hash recall; the delivery rule would silently drop hash pairs (H8); one hash cannot
  tell verbatim from renamed (H6); the verdict cache keys on `verdict_key`, not the
  fingerprint, against two docstrings (H14).
- Wrote `spec.md` (A1–A9), `plan.md` (S1–S6, Design section) and `decisions.md` (D1–D9).
- Next: S1, after the user approves.

## 2026-12-03 — S0: revised after the plan review (PR #41)

- The plan went into review as PR #41 (commit `617c5bd` on `chore/hash-proof-plan`, the folder
  under `.sessions/`). The review raised 10 points and 11 smaller ones. The facts it rests on
  were checked against the code first: the backlog does rule out `not_similar` for verbatim
  copies, `search` passes `excluded`, `suppress` raises without a vector, only `prepare.py:5`
  is stale, the cosine check is at `merge_emit.py:295-296`, and the held-out part is two thirds.
- Folded in as H16–H26, spec A1–A13, D1–D8 revised and D11–D14 added, and a plan of 8
  sessions. The main changes:
  - scope is decided by S1;
  - S1 measures yield and cost, S2 a paired precision comparison with every arm through
    `llm.py`;
  - committed pre-registration;
  - the excluded, overlap, level, cap and base rules;
  - `embed`, `search` and `suppress` handle vectorless units;
  - the findings contract;
  - `p4` keeps `p1`'s system text;
  - `config/v2.toml` only in S8;
  - S4 and S5 split.
- Finding IDs moved from F to H, so they no longer collide with the spec's F-requirements.
- PR #41 was closed unmerged, with a reply mapping each point. The folder went back to
  `.scratchpad/` (local setup, D10).
- Next: S1, after the user approves.
