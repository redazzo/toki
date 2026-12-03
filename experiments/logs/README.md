# Experiment log index

Every entry in this directory, oldest first: what it asked, what it found, and the setting or
ADR it decided. Each cell is a summary; the entry itself is the record, and the entry's own
Question and Decision win where they differ. The log format, and the rule that an entry is
never edited, are in [the experiments README](../README.md#log). This file is not an entry:
add a row here when you add one.

| Date | Entry | Question | Outcome | Decided |
|---|---|---|---|---|
| 2026-11-21 | [baseline-poj104-unixcoder](./2026-11-21-baseline-poj104-unixcoder.md) | v0's embedding model's MAP@R on POJ-104 | Score for E4; whitening lowers it | No decision (baseline) |
| 2026-11-21 | [baseline-reimpl-cli](./2026-11-21-baseline-reimpl-cli.md) | v0 on the re-implementation sets, CLI judge | The judge sets the cost (over N2's budget); precision needs a better ground truth | No decision (baseline) |
| 2026-11-22 | [e1-representation](./2026-11-22-e1-representation.md) | E1: which code representation and transform to embed | `original`, no transform | `representation`, `transform` in `config/v1.toml` (D32) |
| 2026-11-22 | [e3-alignment-calibration](./2026-11-22-e3-alignment-calibration.md) | E3: alignment's transform, τ and gaps | No transform, τ 0.7, gaps 1.0 / 0.5 | `alignment_tau`, `gap_open`, `gap_extend` (D36) |
| 2026-11-22 | [e4-embedding-model](./2026-11-22-e4-embedding-model.md) | E4: which embedding model | Qwen3-Embedding-0.6B (only arm at 80% precision on both sets) | `embedding_model` (D27) |
| 2026-11-23 | [e2-alignment-value](./2026-11-23-e2-alignment-value.md) | E2: does alignment improve precision | No gain beyond one flag in 30 | `alignment_enabled = false` (D39) |
| 2026-11-23 | [phase1-thresholds-and-judge](./2026-11-23-phase1-thresholds-and-judge.md) | Starting embedding threshold; does the judge model matter | 0.65 keeps all hits; Sonnet stays; interim time budget | `embedding_threshold`, `judge_model`, `time_budget_s` (D41) |
| 2026-11-24 | [fragment-retrieval-baseline](./2026-11-24-fragment-retrieval-baseline.md) | Does v1 find copied fragments (fragments-v1) | No: survival far under 0.9 in every band | Gate 1: go on with fragment work |
| 2026-11-24 | [fragment-options](./2026-11-24-fragment-options.md) | Which fragment option on verbatim copies | Arm a best (58/60); windows (b) and hashing (d) 56/60 | Input to [ADR-0008](../../docs/decisions/0008-statement-windows-for-fragments.md) |
| 2026-11-24 | [fragment-edits](./2026-11-24-fragment-edits.md) | The options on edited copies (fragments-v2) | Windows (b) at 0.75 best (mean 0.826) | Input to [ADR-0008](../../docs/decisions/0008-statement-windows-for-fragments.md) (statement windows) |
| 2026-11-24 | [judge-prompt-p2](./2026-11-24-judge-prompt-p2.md) | Does `p2` stop verbatim copies being judged `intentional` | Fails: more right pairs, but more wrong ones | No change; `p1` stays |
| 2026-11-25 | [fragment-built-check](./2026-11-25-fragment-built-check.md) | Does the built window search match the experiment's arm b | Pass, 472 of 472; real control cost 1.07 a patch | No setting |
| 2026-11-25 | [fragment-judged](./2026-11-25-fragment-judged.md) | Does the judge call the pairs windows add duplicates | Fails: no high-confidence verdict on 46 plants | `windows_enabled` stays false in every config |
| 2026-11-29 | [fragment-built-check-rerun](./2026-11-29-fragment-built-check-rerun.md) | The built check again, on the vector cache | Pass; scores drift up to 0.0067 | No setting |
| 2026-11-29 | [fragment-hash-match](./2026-11-29-fragment-hash-match.md) | Can an equal normalised hash prove copies | Feasible at 4 statements and 20 nodes: 91% and 94.5%, no control hit | No decision (recommendation; backlog "Prove copies by normalised hash") |
| 2026-11-29 | [fragment-inline-v1](./2026-11-29-fragment-inline-v1.md) | Can a model generate a large enough synthetic inline set | No: 80 kept of 120 needed | Not frozen; v2 tried |
| 2026-11-29 | [fragment-inline-v2](./2026-11-29-fragment-inline-v2.md) | The same with prompt v2 | No: 94 kept of 120 | Not frozen; synthetic set dropped |
| 2026-11-29 | [phase1-cached-judged-check](./2026-11-29-phase1-cached-judged-check.md) | Does a cached index give the same judged findings | Pass; largest drift 0.0056 | No change (extends [ADR-0009](../../docs/decisions/0009-vector-cache-and-build-scoped-index.md)'s batch noise to judged findings) |
| 2026-11-29 | [sweep-step1](./2026-11-29-sweep-step1.md) | Sweep step 1, public half: copies, near-copies, containers to a budget | Budget holds; 0 block findings on hono | Deferred to the private half |
| 2026-11-30 | [sweep-step1-hono-rerun](./2026-11-30-sweep-step1-hono-rerun.md) | The public half again, roots at any depth | Budget holds; containers cut holds; 0 block findings | Deferred to the private half |
| 2026-11-30 | [sweep-step1-private](./2026-11-30-sweep-step1-private.md) | The private half, and step 1's rule over both | Fails: 0 block findings, containers 0 of 2 | Step 2 not triggered; input to [ADR-0015](../../docs/decisions/0015-report-only-sweep-for-copies-and-near-copies.md) |
| 2026-11-30 | [sweep-step1-audit](./2026-11-30-sweep-step1-audit.md) | The user's audit of the unit-layer hand reads | Step 1 still fails; adapter copies confirmed not worth | Input to [ADR-0015](../../docs/decisions/0015-report-only-sweep-for-copies-and-near-copies.md) |
| 2026-11-30 | [sweep-step2-hono](./2026-11-30-sweep-step2-hono.md) | `yotadiff sweep` on hono, first run | 98 of 300 calls; 11 of 14 worth groups reported | No decision (baseline) |
| 2026-11-30 | [sweep-step2-hono-cached](./2026-11-30-sweep-step2-hono-cached.md) | The sweep regenerated from the verdict cache | No judge call; two worth groups shown as `intentional` | No decision (baseline) |
| 2026-12-02 | [judge-prompt-p3](./2026-12-02-judge-prompt-p3.md) | Does `p3` move held-out copies to actionable | Fails: `p1` already at the ceiling (18 of 18) | No change; `p1` stays |
| 2026-12-02 | [fragment-harvest](./2026-12-02-fragment-harvest.md) | Which public repositories supply real copied fragments | typeorm, mikro-orm, ionic-framework: 123 groups, 249 duplications | The targets in `experiments/target.py` |
| 2026-12-02 | [fragment-real-set](./2026-12-02-fragment-real-set.md) | Is the real fragment set big enough to freeze | Yes: 62 held-out worth, over 30 | `fragments-real-v1` frozen |
| 2026-12-02 | [window-pair-cap](./2026-12-02-window-pair-cap.md) | Does the window pair cap change the built check's costs | No: inert on hono | No setting (the cap went with windows) |
| 2026-12-02 | [fragment-real-search](./2026-12-02-fragment-real-search.md) | Do windows find real copied fragments at a bearable cost | Fails: survival 0.603 (v1 alone 0.595); control cost over 1.0 on two repositories | Windows removed: [ADR-0016](../../docs/decisions/0016-no-statement-windows.md) |
| 2026-12-03 | [phase1-floor-search](./2026-12-03-phase1-floor-search.md) | Does F4 floor 4 find the real fragments floor 5 drops, at a bearable cost | Stops: recovery 29 of 34, diff side holds, index-side cost 1.472 on ionic-framework (bar 1.0) | Go on to the judged run, overriding the failed cost bar (user, 2026-12-03); no setting |
| 2026-12-03 | [phase1-floor-judged](./2026-12-03-phase1-floor-judged.md) | Does the judge call what floor 4 adds actionable, without harm | Fails (a): 2 of 14 newly found worth copies actionable (`p1` calls the rest `intentional`); harm 1 of 70 patches, 0 of 21 functions | Floor 4 not adopted; hash proof next (user, 2026-12-03); no setting |
| 2026-12-03 | [fragment-hash-proof-yield](./2026-12-03-fragment-hash-proof-yield.md) | Hash proof's yield and cost: whole-unit hashes against runs of 4 statements, node floors 20/30/40 | Pass: runs at floor 30 reach 12 of the 14 worth F4 drops at 0.242 / 0.063 / 0.089 pairs a patch; units reach at most 9 | Runs within units, floor 30 named nodes (hash-proof D1 default, D2); no setting |
| 2026-12-03 | [judge-prompt-hash-proof](./2026-12-03-judge-prompt-hash-proof.md) | Does telling `p1` what an equal hash proved make more worth copies actionable, paired, without harm | Pass: told with `not_similar` ruled out for verbatim, 30 of 58 worth pairs actionable against 17 (95% interval 0.104 to 0.333), 1 more of 39 not worth; told with `not_similar` allowed inconclusive | The proof line and `told_strict` form for a later `p4` (hash-proof D3, D8); no setting |
