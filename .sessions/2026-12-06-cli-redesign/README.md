# toki CLI redesign — working memory

Started 2026-12-06. Redesign toki's command line for people new to it: a git-style split
into everyday commands (`check`, `sweep`, `status`, `setup`, `history`) and low-level ones
(`index`, …); one storage home for every command; indexes built on demand; readable output
by default with `--json`; messages that say what happened and what to run next. No backward
compatibility is needed (toki is new; user, 2026-12-06).

**Setup:** Committed: this folder is committed at `.sessions/2026-12-06-cli-redesign/`, so the
plan can be reviewed in a pull request; one branch per session, each updating this folder.
It carries the work across context clears. Workflow: the `multi-session` skill.

Autopilot: on (2026-12-06), mother branch feat/cli-redesign. Under autopilot every session
is one or more commits on that branch, marked `(S<N>)`, and pushed; there is no branch per
session.

The user resumes with: **"Read .sessions/2026-12-06-cli-redesign/README.md and continue autopilot."**

## Files

- `spec.md` — what must be true when the work is done.
- `plan.md` — sessions, their tasks, status, and where to clear context.
- `findings.md` — what the analysis found, with file:line references. Why each task exists.
- `decisions.md` — questions for the user and their answers. Check before asking again.
- `log.md` — one entry per session: what was done, commits, what is left, surprises.
- `docs.md` — the docs ledger: every change a durable doc must reflect, and whether it is
  done. Close-out works from it.
