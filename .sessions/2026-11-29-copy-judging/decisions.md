# Decisions

Questions for the user. Ask each at the start of the session that needs it, record the answer
here with the date, and do not ask again. Q-numbers are this effort's; a D-number elsewhere is
a phase 0 decision (CLAUDE.md).

| ID | Session | Question (with recommendation) | Answer |
|---|---|---|---|
| Q1 | S1 | The cache key (`verdict_key`, `version`) is the one the spec defines (N4); what is missing is a guard on its rule that a changed value needs a new `version` (B6). Which guard? (a) add the judge's identity (`prompt_version`, `judge_model`, `judge_effort`, `judge_backend`, `alignment_enabled`) to the key, keeping `version`, and amend N4 to match; or (b) record a digest of the full config per version on first use and refuse a mismatch, as `experiments/runner.claim_data_dir` does, which would also cover the backlog entry "The index does not record the settings that shaped it". Recommendation: (a) for S1, since it is a contained fix that re-judges old verdicts once; log (b) against that backlog entry as the wider mechanism. | (a) (user, 2026-11-29). |
| Q2 | S2 | Hash measurement: token-count floor arms (e.g. 20/30/50 tokens) as a stand-in for Deslop's 30 nodes, and flattened statement runs (not true siblings) for now? Recommendation: yes; a true node count or sibling runs only if the measurement says hashing is worth building. || Count nodes now (user, 2026-11-29): the parser records a named-node count per statement (`StatementNode.nodes`), and S2 measures with node floors (20/30/50, Deslop's 30 in the middle) on flattened runs. Kept as one session, though about 500 lines, over the session size (user declined splitting it into S2a/S2b). |
| Q3 | S3 | Build the realistic set by asking the model to write new functions that inline existing logic (LLM inlining), leaving history mining for a later confirmation set? Recommendation: yes. | — |
| Q4 | S3/S4 | Who checks that generated cases "make sense in the host"? Recommendation: Claude reviews every kept case and drops bad ones; you spot-check 10 before the set is frozen. | — |
| Q5 | S5 | The judged rule's recall bar: at least 50% of held-out plants actionable on the right pair at **medium or high** confidence (the old rule's high-only bar was near-impossible, since high is rare), keeping the old limits on wrong pairs (≤5% of patches) and added pairs (≤1.0 a patch)? The delivery rule needs `high` from phase 3 (backlog: "High-confidence verdicts are rare"), so a pass at medium would turn windows on for findings phase 3 would not deliver; the rule says so, and the gate reads a pass that way. Recommendation: yes. | — |
| Q6 | S6 | Who labels pairs? The judge is a Claude model, so labels by Claude are not independent of it, and a bias both share shows as agreement, not as "unclear". Recommendation: Claude labels all with a note each; you review the unclear ones, a random sample of 10 clear ones, and any you want. | — |
| Q7 | S7 | Budget: 5 calls a pair over ~75 labelled pairs (S6: ~50, ~10 hard, ~15 short), for four arms (p1, a second p1 run for the noise margin, p2, p3): about 1,500 CLI calls (subscription, no API cost), ~110 min one after another or ~28 min at 4 workers? Recommendation: yes. | — |
| Q8 | S8 | Windows: turn on in a new config version, or supersede ADR-0008 and remove them? Decided from S5's log. | — |
| Q9 | S8 | Adopt p3 (or p2) in a new config version? Decided from S7's log. | — |
| Q10 | S0 | Autopilot off for this effort (step through, one session at a time), because S8 and several rules depend on results you should see? Recommendation: off. | Off: one session at a time (user, 2026-11-29). |
| Q11 | S8 | Build hash proof in production (needs an ADR reversing part of ADR-0008)? Decided from S2's log. | — |
| Q12 | S0 | Start sessions now, from `main`, while PR #28 is open? | Moot: #28 merged on 2026-11-29 before S1 started; this branch was merged with `main` and the cited lines re-checked (findings header). |
| Q13 | S0 | Where does the folder live? | Committed under `.sessions/`, plan raised as its own pull request (user, 2026-11-29). |
