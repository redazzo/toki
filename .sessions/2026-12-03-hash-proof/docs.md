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

- **Record:** S0 planned hash proof as measure (S1–S2), decide (S3), build (S4–S6).
- **Backlog:** statement runs and runs over sub-blocks (D1), with S1's numbers as trigger;
  the sweep's copy layer told the proof (F11); the within-file form stays where it is (F15).
- **ADR candidates:** ADR-0017 hash proof (S3; D2, D3, D7, D8).
