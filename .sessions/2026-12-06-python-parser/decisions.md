# Decisions

Questions for the user. Ask each at the start of the session that needs it, record the answer
here with the date, and do not ask again.

Under autopilot, a question with no answer is not asked; its answer is marked `assumed`
(see `multi-session`, "Autopilot").

| ID | Session | Question (with recommendation) | Answer |
|---|---|---|---|
| D1 | S1 | Extract the language-generic tree-sitter code from `ts_parser.py` into a shared module before writing the Python parser (F3), or write the Python parser on its own and leave the duplication? Recommendation: extract first, with TS output byte-identical (A3); otherwise toki's first self-check would flag its own two parsers. | — |
| D2 | S2 | What counts as "exported" for Python (F4)? Recommendation: names in `__all__` when the module defines a literal `__all__`; otherwise top-level names without a leading `_`; methods follow their class, `_`-prefixed members are private. | — |
| D3 | S2 | Are lambdas bound to a name (`f = lambda x: ...`) units? Recommendation: no; most fall under `min_statements` anyway. Revisit if the experiment misses them. | — |
| D4 | S4 | One new config (`v3` = v2 + Python globs + language-neutral prompt p5) for both languages, or a Python-only config beside v2? Recommendation: one `v3` for both; the globs don't overlap, and p5 keeps the meaning of the prompt. TS behaviour under v3 differs only by prompt wording. | — |
| D5 | S4 | Fix F9 (all of `src/toki` in one module) by letting `module_of` take a multi-segment root such as `src/toki`, or leave it for now? Recommendation: leave it; one module only means every pair is `same_module`, which the judge already handles. Backlog entry with trigger "self-check findings suffer from module scope". | — |
| D6 | S5 | Experiment scope: a planted partial-clone set on toki's `src/toki` (30 cases, one judged run ≈1.5 h on the `claude` CLI, no API spend) plus a retrieval screen and a cached-verdict threshold sweep. Recommendation: yes, that set only; reimpl set to backlog. | — |
| D7 | S6 | Make `v3` the default config the commands run (`DEFAULT_CONFIG` in `cli.py:93`), or keep v2 default and have this repo's `.toki/config.toml` extend v3? Recommendation: make v3 the default if S5 passes its rule (it is v2 plus Python), with a version bump; otherwise extend v3 here only. | — |
| D8 | S6 | Does this work need an ADR (toki supports Python; a new default config)? Recommendation: no new ADR — a new adapter behind an existing port is in the Style, and the config change traces to its experiment entry; the record covers the rest. | — |
| D9 | S0 | Local or committed folder? | Committed (2026-12-06): the user asked to commit, push and open a pull request on the plan for review. |
