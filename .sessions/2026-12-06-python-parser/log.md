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
