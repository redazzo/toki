# Log

## 2026-12-03 — S0: analysis and planning

- Three read-only agents covered the docs (backlog, record, floor and prompt logs, spec,
  ADR-0014/15/16), `experiments/` (hash_match, runners, datasets, pre-registration, llm.py)
  and the product code (fingerprint, prepare, store, search, judge, delivery, sweep).
  Findings F1–F15 in `findings.md`.
- Surprises: every copies set is hash-built (F1), so S1–S2 measure collisions and the judge,
  not hash recall; the delivery rule would silently drop hash pairs (F8); one hash cannot
  tell verbatim from renamed (F6); the verdict cache keys on `verdict_key`, not the
  fingerprint, against two docstrings (F14).
- Wrote `spec.md` (A1–A9), `plan.md` (S1–S6, Design section) and `decisions.md` (D1–D9).
- Next: S1, after the user approves.
