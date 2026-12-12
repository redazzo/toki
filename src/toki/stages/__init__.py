"""One filter per spec stage: map_units, prepare, embed, search, suppress, align, judge,
merge_emit; the families stage after it (`families`, ADR-0025); and the sweep's `group`,
`deliberate` and `emit_groups` (ADR-0015).

A stage imports only `toki.model` and `toki.ports`, never another stage or an
adapter (ADR-0001).
"""
