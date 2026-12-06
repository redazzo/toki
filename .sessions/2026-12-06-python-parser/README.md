# toki checks Python, and checks itself — working memory

Started 2026-12-06. Teach toki to parse Python (a second `Parser` adapter), ship a config that
fits Python, check the thresholds on toki's own code in a logged experiment, then set toki up
on this repository so its sessions run `toki check`.

**Setup:** Committed: this folder is committed at `.sessions/2026-12-06-python-parser/` so the
plan can be reviewed in a pull request; one branch per session, each carrying this folder's
updates.
Autopilot: on (2026-12-06), mother branch feat/python-parser. Sessions commit locally; push once at the end (D12).
It carries the work across context clears. Workflow: the `multi-session` skill.

The user resumes with: **"Read .sessions/2026-12-06-python-parser/README.md and continue autopilot."**

## Files

- `spec.md` — what must be true when the work is done.
- `plan.md` — sessions, their tasks, status, and where to clear context.
- `findings.md` — what the analysis found, with file:line references. Why each task exists.
- `decisions.md` — questions for the user and their answers. Check before asking again.
- `log.md` — one entry per session: what was done, commits, what is left, surprises.
- `docs.md` — the docs ledger: every change a durable doc must reflect, and whether it is
  done. Close-out works from it.
- `report.md` — autopilot only: the report of the whole effort, written at the end.
