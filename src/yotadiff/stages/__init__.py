"""One filter per spec stage: map_units, prepare, embed, search, suppress, align, judge,
merge_emit.

A stage imports only `yotadiff.model` and `yotadiff.ports`, never another stage or an
adapter (ADR-0001).
"""
