# Docs ledger

Every change a durable doc must reflect, logged by the session that made it. Close-out
works through this file; nothing here may be left `open` when the folder is deleted.

Status values: `done` (the doc was changed in that session), `open` (still to do; say who
does it), `none` (checked; no doc needs it, and why).

## Changes

| Session | What changed | Doc that owns it | Status |
|---|---|---|---|
| S1 | New `adapters/tree_sitter_common.py`: `UnitMaker` (units from byte offsets, char and line index, node counts) and node helpers moved out of `ts_parser.py`; TS output byte-identical | `docs/reference/diff-check-pipeline.md` (Adapters table), `docs/reference/architecture.md` (modules table), `CLAUDE.md` (Architecture, Modules: eight modules with no port) | done |
| S1 | Backlog entry "Left by the hash-proof build" named `ts_parser.py` `_named_nodes`/`_node_count`, now in `tree_sitter_common.py` | `docs/backlog.md` | done |
| S1 | Pipeline reference "The TypeScript parser" section | `docs/reference/diff-check-pipeline.md` | none: it names no moved helper and no behaviour changed |

## Renames and removals

Old names that docs may still use. Close-out greps `docs/` and CLAUDE.md for each one.

| Session | Old name | New name, or "removed" |
|---|---|---|
| S1 | `ts_parser._named_nodes`, `_FileParse._node_count`, `_make`, `_CharIndex` | `tree_sitter_common.named_spans`, `UnitMaker.node_count`, `UnitMaker.make`, `_CharIndex` |

## For close-out

- **Record:** S1 — the TypeScript parser's generic half moved to `adapters/tree_sitter_common.py`; hono v4.13.19's 4316 units from 458 files dumped before and after, byte-identical.
- **Backlog:** —
- **ADR candidates:** D8 (S6) — Python support and a new default config; recommendation: no ADR.
