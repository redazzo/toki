"""Implementations of the ports: tree-sitter, embedder, vector index, git, store.

All network, model, database and file I/O lives here (N5). Imported only by
`toki.pipeline`, `toki.cli` and `toki.commands` (ADR-0033, decision 4).
"""
