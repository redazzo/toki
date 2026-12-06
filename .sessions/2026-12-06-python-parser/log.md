# Log

## 2026-12-06 — S0: analysis and planning

- Three read-only agents mapped: the Parser contract and ts_parser.py; TypeScript assumptions
  outside the parser (config, status, judge prompt, modules); the experiment tooling. Findings
  F1–F17 in `findings.md`.
- Surprise: `toki status` says `ready` in this repo although nothing here can be parsed (F7);
  the judge prompt names TypeScript (F5); all of `src/toki` is one F14 module (F9).
- Wrote `spec.md` (A1–A8), `plan.md` (S1–S6, with S5 split into S5a/S5b) and
  `decisions.md` (D1–D8).
- Moved the folder to `.sessions/` (D9) and opened a pull request on branch
  `chore/python-parser-plan` so the plan can be reviewed.
- Next: user approval of spec and plan (S0 stays `in progress`), then S1.

## 2026-12-06 — S0: plan revised after the PR #56 review

- Folded in the review: D5 decided (fix `module_of` now, new session S3b before S5a); D1,
  D2, D3, D4, D6, D7, D8 recommendations revised; D10 (docstrings) added; F18 (p5 untested on
  TypeScript) added; F4, F6, F7, F9, F15 extended; A3, A5, A6, A7 revised.
- `CLAUDE.md` "Stop points are enforced" brought in line with commit 8086278, which moved
  `git push` to `allow`.
- Next: S1, once the user approves the plan and says whether autopilot runs.
