# Decisions

Questions for the user. Ask each at the start of the session that needs it, record the answer
here with the date, and do not ask again.

| ID | Session | Question (with recommendation) | Answer |
|---|---|---|---|
| D1 | S1 | Key cached verdicts by the judge's full identity (config version + prompt + model + effort), so any judge change re-judges? Recommendation: yes; old cached verdicts are simply re-judged once. | — |
| D2 | S2 | Hash measurement: token-count floor arms (e.g. 20/30/50 tokens) as a stand-in for Deslop's 30 nodes, and flattened statement runs (not true siblings) for now? Recommendation: yes; a true node count or sibling runs only if the measurement says hashing is worth building. | — |
| D3 | S3 | Build the realistic set by asking the model to write new functions that inline existing logic (LLM inlining), leaving history mining for a later confirmation set? Recommendation: yes. | — |
| D4 | S3/S4 | Who checks that generated cases "make sense in the host"? Recommendation: Claude reviews every kept case and drops bad ones; you spot-check 10 before the set is frozen. | — |
| D5 | S5 | The judged rule's recall bar: at least 50% of held-out plants actionable on the right pair at **medium or high** confidence (the old rule's high-only bar was near-impossible, since high is rare), keeping the old limits on wrong pairs (≤5% of patches) and added pairs (≤1.0 a patch)? Recommendation: yes. | — |
| D6 | S6 | Who labels pairs? Recommendation: Claude labels all with a note each; you review the unclear ones and any you want. | — |
| D7 | S7 | p3 budget: 5 calls a pair, about 600 CLI calls (subscription, no API cost, ~45 min)? Recommendation: yes. | — |
| D8 | S8 | Windows: turn on in a new config version, or supersede ADR-0008 and remove them? Decided from S5's log. | — |
| D9 | S8 | Adopt p3 in a new config version? Decided from S7's log. | — |
| D10 | S0 | Autopilot off for this effort (step through, one session at a time), because S8 and several rules depend on results you should see? Recommendation: off. | — |
| D11 | S8 | Build hash proof in production (needs an ADR reversing part of ADR-0008)? Decided from S2's log. | — |
| D12 | S0 | Start sessions now, from `main`, while PR #28 is open? Recommendation: yes — S1 to S7 barely touch Track A's files (expected overlap: `docs/backlog.md`, `experiments/README.md`, the pipeline reference); rebase onto `main` once #28 merges. | — |
| D13 | S0 | Where does the folder live? | Committed under `.sessions/`, plan raised as its own pull request (user, 2026-11-29). |
