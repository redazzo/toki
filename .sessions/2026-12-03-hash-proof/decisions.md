# Decisions

Questions for the user. Ask each at the start of the session that needs it, record the answer
here with the date, and do not ask again.

Under autopilot, a question with no answer is not asked; its answer is marked `assumed`
(see `multi-session`, "Autopilot").

| ID | Session | Question (with recommendation) | Answer |
|---|---|---|---|
| D1 | S1 | Scope: units only, statement runs too, or issue #25's within-file form first? Recommendation: **units only** (functions and sub-blocks of any statement count). Runs bring windows back into the index (ADR-0016) and a callback gap (F13); #25's one-statement copies stay out until a second miss (F15). Runs go to the backlog with S1's numbers as their trigger. | — |
| D2 | S1 | Size floor for a hash match: statements, named nodes, or both; and does F4 change? Recommendation: **named nodes only**, starting at 20 (the sweep's `sweep_copy_nodes`, the run4@20 rule), with S1 sweeping 20/30/40 and its rule choosing; **F4's statement floor stays for the cosine path** and does not apply to hash matching. | — |
| D3 | S2 | Verbatim versus renamed: what is the judge told? Recommendation: both get a proof line. Verbatim: "the two units are identical token for token". Renamed: "identical after identifiers and literals are abstracted", naming the differing identifiers and literals. `not_similar` stays allowed for both (the backlog's corrected proposal), and the line says size alone is no reason for `intentional`. | — |
| D4 | S1 | The rules, written before the runs. Recommendation: S1 passes if, at the chosen node floor, ≥ 18 of 20 sampled non-mirror hash pairs are copies (as for run4@20), and non-mirror hash pairs per indexed 1,000 units stay under a bound S1 states before running. S2 passes if the told variant makes more worth pairs actionable than `p1` with a Wilson lower bound above `p1`'s, and makes no more not-worth pairs actionable than `p1` does (+1 allowed). Script and code SHA-256s go in the log before each run. | — |
| D5 | S1 | Collision repositories. Recommendation: the pinned public targets **typeorm, mikro-orm and ionic-framework**, with hono for comparison; mirror trees counted apart, not dropped. No private repository (ADR-0014 would keep its outputs outside the tree; counts only). | — |
| D6 | S1 | Who labels S1's blind sheet (copy? worth acting on?)? Recommendation: **you label a seeded sample of about 40 pairs**, item ids hidden. Self-labelling is what the PR #40 review faulted (F2). Autopilot pauses for it. Alternative: the session labels and you audit 10. | — |
| D7 | S3 | A sub-floor unit has no vector: does a hash pair carry a cosine? Recommendation: make `Scores.embedding_cosine` optional (`None` for hash-only units) and break merge ties by proof first, then width, then cosine. No embedding on the fly: it would cost the N2 budget for no decision. | — |
| D8 | S3 | Does a verbatim proof rule out `not_similar`? Recommendation: **no**, `not_similar` stays allowed for every pair (the backlog's corrected proposal), so the judge keeps one way to drop boilerplate. Revisit only if S2 shows verbatim worth pairs still landing in `not_similar`. | — |
| D9 | S4 | Hash-only units in the index: store the full unit or only id, location, fingerprints and node count? Recommendation: **the full unit**, as for every other unit, so the judge and merge see code; the size cost is measured in S4 and noted in the record. | — |
| D10 | S0 | Setup: local or committed? | Committed (2026-12-03): the user asked to commit and push the plan for review; the folder moved to `.sessions/`. |
