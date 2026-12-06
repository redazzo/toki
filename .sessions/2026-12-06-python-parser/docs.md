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
| S2 | New `adapters/py_parser.py` (`PythonParser`: `.py`/`.pyi`; units, sub-blocks, docstrings, tokens, statements, node counts, exports per D2/D3/D10); not wired into `make_parser` yet (S3) | `docs/reference/diff-check-pipeline.md` (Adapters table, new section "The Python parser") | done |
| S2 | `tree_sitter_common.py` now also holds the walk (`TreeWalk`, `Pending`, `Frame`, hooks; sub-block symbol `<fn>.<kind>@<n>`; functions-then-blocks order) and the token loop (`tokens`, `TokenRules`); `named_spans` takes a skip predicate and `uncounted` types; TS output byte-identical | `docs/reference/diff-check-pipeline.md` (Adapters table), `CLAUDE.md` (Architecture, Modules) | done |
| S2 | New dependency `tree-sitter-python`; `tree_sitter_python` added to the import-linter I/O contract | `pyproject.toml` (the contract is the doc) | done |
| S2 | Backlog "Left by the hash-proof build" named the `_tokens` walk, now `tree_sitter_common.tokens`, shared by both parsers | `docs/backlog.md` | done |
| S2 | Docs that say toki parses TypeScript only (F16) | site pages and guides | open: S3/S6, once a check can see Python |

## Renames and removals

Old names that docs may still use. Close-out greps `docs/` and CLAUDE.md for each one.

| Session | Old name | New name, or "removed" |
|---|---|---|
| S1 | `ts_parser._named_nodes`, `_FileParse._node_count`, `_make`, `_CharIndex` | `tree_sitter_common.named_spans`, `UnitMaker.node_count`, `UnitMaker.make`, `_CharIndex` |
| S2 | `ts_parser._Pending`, `_Frame`, `_FileParse._visit`/`_block`/`_unit`/`_scope_name`/`_container_exported`, `_tokens`, `_template` | `tree_sitter_common.Pending`, `Frame`, `TreeWalk._visit`, hooks `block`/`function_statements`/`scope_name`/`container_exported`, `tokens`, `_template` |

## For close-out

- **Record:** S1 — the TypeScript parser's generic half moved to `adapters/tree_sitter_common.py`; hono v4.13.19's 4316 units from 458 files dumped before and after, byte-identical.
- **Record:** S2 — `PythonParser` on the shared base (walk, sub-block symbols and token loop now shared); hono dump still byte-identical; on toki's own `src/`, `tests/`, `experiments/` (162 files) it gives 2698 function units and 2461 sub-blocks. Node counts leave out Python `block` nodes and string quotes so they stay comparable with TypeScript's; S5a's grammar comparison checks the floors.
- **Backlog:** —
- **ADR candidates:** D8 (S6) — Python support and a new default config; recommendation: no ADR.
