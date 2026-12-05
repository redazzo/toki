# Log

## 2026-12-06 — S0: analysis and planning

- Three read-only agents covered the CLI and messages, the pipeline and storage, and the
  docs, tests and callers. Findings F1–F19 in `findings.md`.
- User decided: no backward compatibility; add `toki answer`; include `toki setup`.
- Wrote `spec.md` (A1–A16), `plan.md` (Design; S1–S11) and `decisions.md` (D1–D10).
- Moved the folder from `.scratchpad/` to `.sessions/` (committed setup, D0d) and opened a PR
  for the plan, at the user's request. Not yet approved; autopilot not started.
- Next: S1 (the ADRs), after the user approves the spec and plan.

## 2026-12-06 — S0: plan revised after the PR #50 review

- Addressed the broad review, the decision recommendations and ten line comments on PR #50.
- S1 now writes two ADRs that supersede ADR-0019, 0009 and 0013 (D12) instead of amending
  ADRs that already have two amendments.
- Split S3 into S3a (home and lock) and S3b (on-demand builds; review drops its own lock so
  `main` keeps working); split S4 into S4a (`check`), S4b (`history`), S4c (global options);
  split S11 into S11a (guides) and S11b (close-out). 15 sessions after S0.
- Lock semantics stated (D13); `--data` dropped everywhere (D11); `review` stub for existing
  callers (D14); D7 and D9 moved to S1; recommendations for D1–D5, D7–D10 revised.
- Spec marked proposed; criteria point at their open decisions; manual checks for A1, A8 and
  A9 given sessions; A7 named in S8–S10; the judge clearance note (F21) added to A12, A13, A15.
- Findings corrected (F3, F6, F14, F15, F17, F18) and F20, F21 added.
- Still awaiting the user's approval of the spec and plan; autopilot not started.
