# Docs ledger

Every change a durable doc must reflect, logged by the session that made it. Close-out
works through this file; nothing here may be left `open` when the folder is deleted.

Status values: `done` (the doc was changed in that session), `open` (still to do; say who
does it), `none` (checked; no doc needs it, and why).

## Changes

| Session | What changed | Doc that owns it | Status |
|---|---|---|---|

## Renames and removals

Old names that docs may still use. Close-out greps `docs/` and CLAUDE.md for each one.

| Session | Old name | New name, or "removed" |
|---|---|---|

## For close-out

- **Record:** S0 planned hash proof as measure (S1–S2), decide (S3), build (S4–S8). The plan
  was reviewed in PR #41 (closed unmerged) and revised.
- **Backlog:** whichever of units or runs D1 does not take, with S1's numbers as the trigger.
  The sweep's copy layer told the proof (H11). The within-file form stays where it is (H15).
  The H26 items left there: the parser's single walk, and the floor-runner fixes no session
  touches.
- **ADR candidates:** ADR-0017 hash proof (S3; D1–D3, D7, D8, D11–D14).
