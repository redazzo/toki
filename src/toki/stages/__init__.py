"""One filter per spec stage: map_units, prepare, embed, search, suppress, align and
merge_emit (stage 7, the judge, is removed: ADR-0035); and the sweep's `group`, `deliberate`
and `emit_groups` (ADR-0037).

A stage imports only `toki.model` and `toki.ports`, never another stage or an
adapter (ADR-0033).
"""
