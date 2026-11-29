# Plan

7 sessions after S0, then a gate. Clear context between them (marked ✂). Sessions S1–S7 are
each one branch cut from `main`, sized by `simple-session`, "Check the size". Autopilot is off
(Q10): one session at a time.

Order: the cheap deterministic hash measurement first (S2), which needs no new data; then the
realistic set (S3 builder, S4 generation), searched and then judged under p1 (S5); hand labels
(S6) before the prompt experiment that reads them (S7); ending at the gate (S8), where you
decide windows, the prompt and hashing from the logs. Production work past the gate is
planned then. S1, the verdict-cache guard, is a production fix off this path: no experiment
reads the verdict cache (B6), so it can run at any point before the gate.

Status values: `todo`, `in progress`, `done`, `skipped`.

## Design

- **Style:** unchanged. S1 is a fix inside the hexagonal edges (store adapter key, stage 5/7).
  S2 adds a named-node count per statement to the parser adapter, the model and the units
  JSON (Q2), which nothing in production reads before the gate; S2–S6 are otherwise
  `experiments/` (a second composition root, ADR-0002): new runners, datasets and
  append-only logs. No production setting changes before the gate.
- **Modules touched:**
  - S1: `stages/judge.py`, `stages/suppress.py` and/or the store's verdict key, or a config
    digest (Q1). Docs: the spec's N4, `docs/reference/configuration.md` ("Versions"), the
    pipeline reference (stage 5's cache), and the backlog entry "Cached verdicts are never
    evicted", which states the key.
  - S2–S6: `experiments/` only: a hash-measurement runner; `fragment_inline.py` (generator);
    dataset parameters for `fragment_judged.py`, `fragment_built_check.py` and
    `prompt_check.py`; a labels file and its loader. Doc: `experiments/README.md`.
  - S7: `experiments/` (the prompt run and its log) **and package code**:
    `src/yotadiff/adapters/claude_judge.py` gets a `p3` entry in `_PROMPTS`, in no config
    until the gate. So S7 runs the full package checks (import contracts, mypy) and updates
    the doc that owns the judge prompts: the pipeline reference, `claude_judge`'s prompt
    versions.
- **Reused:** `reimplement.py` (prompt cache, `make_case`, `similarity`), `llm.make_ask`,
  `select_seeds` strata, `fragment_options` arm (d), `fragment_retrieval.Harness`,
  `runner.load_dataset`/`is_right`, `common.unique_by_fingerprint`, `prompt_check` held-out
  mechanics, `model/fingerprint.py` and `prepare`'s normalisation.
- **New:** `experiments/fragment_inline.py` and dataset `fragments-inline-v1`; a hash-
  measurement runner; a labelled-pairs file (`experiments/datasets/labels-*.json`); prompt `p3`.
- **Boundaries and constraints at risk:** ADR-0003 (only public pinned target code goes to a
  model; generation and judging use hono). ADR-0008 (windows) and N1 (precision first) are
  decided at the gate, not before; superseding ADR-0008 or adopting hash proof each needs a new
  ADR there. Experiment logs are append-only, with the rule written before each run.
- **Shared build:** S5–S7 score against one frozen build of hono under `config/v1.toml`, so
  build-to-build score drift (findings, "Build scores move between builds") cannot move a case
  across a cut between sessions; each log reports the cases within 0.007 of a cut.

---

## S0 — Analysis and planning — `done`

## S1 — Guard the verdict cache against judge changes under one version (B6) — `done`

Branch: `fix/verdict-cache-judge-identity`
Needs: none (off the critical path; any time before S8)
Files: `src/yotadiff/stages/judge.py`, `src/yotadiff/stages/suppress.py`, possibly
`src/yotadiff/model/config.py` / `adapters/sqlite_store.py`, tests; docs as in Design.

Ask Q1 first.

1. Verify B6. 2. Build the guard Q1 chooses (no schema change if the key column can carry it).
3. Test: a changed `prompt_version` (and each other judge field) under the same `version`
misses the cache, or is refused. 4. Docs: N4, configuration "Versions", pipeline reference,
the backlog entry "Cached verdicts are never evicted"; if Q1 is (a), a line on (b) under "The
index does not record the settings that shaped it". 5. `scripts/check`, review, propose commit
and PR.

User involvement: Q1; commit/PR yes.

✂ **Clear context.**

## S2 — Measure normalised-hash matches offline (B7, B8) — `done`

Branch: `test/hash-match-measure`
Needs: none

Q2 answered: count nodes. About 500 lines, kept as one session (Q2).

0. `StatementNode.nodes`: named tree-sitter nodes in the statement's span, counted by
   `ts_parser`, stored in the units JSON (`None` in older builds); test; pipeline reference.
1. Write the question and rule in a new log first; hash the script before the run.
2. Runner: hash units and statement runs of 2–8 (stride 1) with node-count floor arms; count
   right vs wrong equal-hash pairs on partial-v1, fragments-v1 (with controls) and the edited
   set, and equal-hash collisions among hono's own units and runs per floor.
3. Test, README section, log. No production change.

User involvement: commit/PR yes.

✂ **Clear context.**

## S3 — Inline-fragment generator (B2) — `done`

Branch: `test/fragment-inline-generator`
Needs: none

Q3, Q4 answered.

1. `experiments/fragment_inline.py` modelled on `reimplement.py`, importing its prompt cache,
   `make_case` and `similarity` rather than copying them: donor selection, prompt v1, locating
   the copied run by alignment, rejection rules, a count of rejections by reason. Tests with a
   fake `ask`.
2. README section. No generation run yet (that is S4), and the dataset parameters for the
   judged scripts wait for S5, the first session to need them.

Size: `reimplement.py` is 441 lines with 279 lines of tests. If the estimate still passes the
session size, split the alignment and rejection rules into S3b.

User involvement: commit/PR yes.

✂ **Clear context.**

## S4 — Generate and freeze `fragments-inline-v1` (B2) — `done` (not frozen; effort closed, Q16)

Branch: `test/fragments-inline-v1`
Needs: S3

Ask Q14 first (the donor pool is 81, S3's log).

1. Before generating, fix in the log the three disjoint parts and a minimum kept count: an
   in-sample part (~30 cases, for drafting p3), S5's held-out part (~60, judged under p1), and
   S6's part (~50, never judged before it is labelled): about 140 kept cases. If ~120 donors
   fall short after rejections, widen the donor pool or allow a second host per donor.
2. Run generation on the CLI (subscription; ~150–250 calls). Log the rejection count by reason
   (findings, "Selection effect").
3. Review every kept case for "makes sense in its host"; you spot-check a sample (Q4).
4. Fix the split by seed; freeze the dataset with provenance.

User involvement: spot-check (Q4); commit/PR yes.

✂ **Clear context.**

## S5 — Search, then judge, the realistic set under p1 (B1, B3) — `skipped` (Q16)

Branch: `test/fragment-inline-judged`
Needs: S4

Ask Q5 first.

1. Parameterise `fragment_judged.py` / `fragment_built_check.py` by dataset (B3). Build the
   frozen build S5–S7 share (Design).
2. Retrieval log first (v1 and windows on S5's held-out part; rule written first). The rule
   says the retrieval figures are an upper bound (findings, "Selection effect").
3. Judged log under p1 on S5's held-out part, rule written first (Q5, including its line on
   `high` and delivery), with the (b)/(c) controls on reimpl and partial sets.

User involvement: commit/PR yes.

✂ **Clear context.**

## S6 — Hand-labelled pairs (B5) — `skipped` (Q16)

Branch: `test/labelled-pairs`
Needs: S4 (S6's part, which S5 did not judge)

Ask Q6 first.

1. Check whether `prompt_check.in_sample` still finds its stores (B5; backlog "Phase 0
   experiment scripts no longer find their judged stores"). If not, pin the old directories as
   `cached_judged_check.py` does, or draft from S4's in-sample part instead; say which in the
   log.
2. Labels file format and loader; parameterise `prompt_check.py` by dataset and labels.
3. Draw the pair set from S6's part only (~50 pairs ≥ 0.65, one per case, plus ~10 deliberately
   hard near-copies), and add ~15 fresh short blocks (3–4 statements, verbatim, in a host),
   drawn like partial-v1 under a new seed with its donors excluded, since partial-v1's
   held-out part is seen and S4's set holds no copies under 5 statements (B4).
4. Label each dup / not-dup / unclear with a note (Q6), before any verdict on these pairs is
   read.

User involvement: review labels (Q6); commit/PR yes.

✂ **Clear context.**

## S7 — Prompt p3 against p1 and p2 on labelled pairs (B4) — `skipped` (Q16)

Branch: `test/judge-prompt-p3`
Needs: S6

Ask Q7 first.

1. Write p3's hypothesis in the log before drafting it: what p3 changes from p2 and why that
   should stop a p019-type flag. p2 already says size or place never dismisses a verbatim copy
   and a different condition means not a copy (B4), so restating that is not a hypothesis.
   One candidate: have the judge list the conditions, callees and data flow that differ before
   it applies the copy rule. Draft only from in-sample reasons.
2. Run the second p1 arm first and write the noise margin from p1 against p1 into the rule:
   p3 (and p2) pass with more right pairs actionable than p1, and no more actionable calls or
   majorities on not-dup pairs than p1 plus that margin. Dup-labelled pairs are reported, not
   counted as errors. Arms p1, p1 again, p2, p3; 5 calls a pair (~1,500 calls, Q7).
3. p3 goes in `_PROMPTS`, in no config. Pipeline reference (prompt versions). Log.

User involvement: commit/PR yes.

✂ **Clear context.**

## S8 — Gate: decide from the logs — `skipped` (Q16)

Needs: S1, S2, S5, S7

Ask Q8 (windows), Q9 (p3 or p2), Q11 (hashing) with the results in hand. Then write the ADRs
and plan the production sessions that follow (a windows-on config version or ADR-0008
superseded and windows removed; a config version with the chosen prompt; hash proof per B9),
appended to this plan. No branch: S8 decides and plans.

User involvement: the three decisions.

✂ **Clear context.**

## Close-out — `todo`

Q16: the effort stops after S4. Docs-only branch: a record (S1–S4), backlog updates (the two
High entries' triggers point at the sweep's real copies; the ledger's backlog lines), every
ledger row closed, then ask before deleting this folder. The sweep is a new effort.
