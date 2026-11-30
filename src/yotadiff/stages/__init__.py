"""One filter per spec stage: map_units, prepare, embed, search, suppress, align, judge,
merge_emit; and the sweep's `group`, `deliberate` and `emit_groups` (ADR-0015).

A stage imports only `yotadiff.model` and `yotadiff.ports`, never another stage or an
adapter (ADR-0001).
"""
