# Plan

7 sessions after S0, then a gate. Clear context between them (marked ✂). Each session is one
branch cut from `main`, sized by `simple-session`, "Check the size".
Order: the small production bug first (S1), since S6 changes the prompt and must not reuse
stale verdicts; the cheap deterministic hash measurement next (S2), which needs no new data;
then the realistic set (S3 builder, S4 generation), searched before it is judged (S5); hand
labels before the prompt experiment that reads them (S6); the judged runs (S5's judged part,
S7) last, ending at the gate (S8), where you decide windows, the prompt and hashing from the
logs. Production work past the gate is planned then.

Status values: `todo`, `in progress`, `done`, `skipped`.

## Design

- **Style:** unchanged. S1 is a fix inside the hexagonal edges (store adapter key, stage 5/7).
  Everything else is `experiments/` (a second composition root, ADR-0002): new runners,
  datasets and append-only logs. No production setting changes before the gate.
- **Modules touched:**
  - S1: `stages/judge.py`, `stages/suppress.py` and/or the store's verdict key, so a cached
    verdict is keyed by the judge's identity (version, prompt, model, effort).
  - S2–S7: `experiments/` only: a hash-measurement runner; `fragment_inline.py` (generator);
    dataset parameters for `fragment_judged.py`, `fragment_built_check.py` and
    `prompt_check.py`; a labels file and its loader; a `p3` prompt drafted in
    `adapters/claude_judge.py` (a new entry in `_PROMPTS`, in no config until the gate).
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

---

## S0 — Analysis and planning — `in progress`

## S1 — Key cached verdicts by the judge's identity (F6) — `todo`

Branch: `fix/verdict-cache-judge-identity`
Needs: none
Files: `src/yotadiff/stages/judge.py`, `src/yotadiff/stages/suppress.py`, possibly
`src/yotadiff/model/config.py` / `adapters/sqlite_store.py`, tests, `docs/reference/diff-check-pipeline.md`

Ask D1 first.

1. Verify F6. 2. Key the cache on version + prompt + model + effort (no schema change if the
key column can carry it). 3. Test: a changed `prompt_version` under the same `version` misses
the cache. 4. Pipeline reference (stage 5 cache key). 5. `scripts/check`, review, propose commit
and PR.

User involvement: D1; commit/PR yes.

✂ **Clear context.**

## S2 — Measure normalised-hash matches offline (F7, F8) — `todo`

Branch: `test/hash-match-measure`
Needs: none

Ask D2 first.

1. Write the question and rule in a new log first; hash the script before the run.
2. Runner: hash units and statement runs of 2–8 (stride 1) with token-count floor arms; count
   right vs wrong equal-hash pairs on partial-v1, fragments-v1 (with controls) and the edited
   set, and equal-hash collisions among hono's own units and runs per floor.
3. Test, README section, log. No production change.

User involvement: commit/PR yes.

✂ **Clear context.**

## S3 — Inline-fragment generator (F2, F3) — `todo`

Branch: `test/fragment-inline-generator`
Needs: none

Ask D3, D4 first.

1. `experiments/fragment_inline.py` modelled on `reimplement.py`: donor selection, prompt v1,
   cache, locating the copied run by alignment, rejection rules. Tests with a fake `ask`.
2. Parameterise `fragment_judged.py` / `fragment_built_check.py` by dataset.
3. README section. No generation run yet (that is S4).

User involvement: commit/PR yes.

✂ **Clear context.**

## S4 — Generate and freeze `fragments-inline-v1` (F2) — `todo`

Branch: `test/fragments-inline-v1`
Needs: S3

1. Run generation on the CLI (subscription; ~120–200 calls).
2. Review every kept case for "makes sense in its host"; you spot-check a sample (D4).
3. Fix the held-out split by seed; freeze the dataset with provenance.

User involvement: spot-check (D4); commit/PR yes.

✂ **Clear context.**

## S5 — Search, then judge, the realistic set under p1 (F1) — `todo`

Branch: `test/fragment-inline-judged`
Needs: S4, S1

Ask D5 first.

1. Retrieval log first (v1 and windows on the held-out part; rule written first).
2. Judged log under p1 on the held-out part, rule written first (D5), with the (b)/(c)
   controls on reimpl and partial sets.

User involvement: commit/PR yes.

✂ **Clear context.**

## S6 — Hand-labelled pairs (F5) — `todo`

Branch: `test/labelled-pairs`
Needs: S4 (for fresh held-out cases)

Ask D6 first.

1. Labels file format and loader; parameterise `prompt_check.py` by dataset and labels.
2. Draw a fresh held-out pair set (~50–60 pairs ≥ 0.65, one per case, plus ~10 deliberately
   hard near-copies); label each dup / not-dup / unclear with a note (D6).

User involvement: review labels (D6); commit/PR yes.

✂ **Clear context.**

## S7 — Prompt p3 against p1 on labelled pairs (F4) — `todo`

Branch: `test/judge-prompt-p3`
Needs: S1, S6

Ask D7 first.

1. Draft p3 from p2, only from in-sample reasons: size or a cross-module place never dismisses
   a verbatim copy; an extra or different condition means not a copy.
2. Rule first: p3 has more right pairs actionable than p1 and no more actionable calls or
   majorities on not-dup pairs; dup-labelled pairs reported, not counted as errors. 5 calls a
   pair (~600 calls).
3. p3 goes in `_PROMPTS`, in no config. Log.

User involvement: commit/PR yes.

✂ **Clear context.**

## S8 — Gate: decide from the logs — `todo`

Needs: S2, S5, S7

Ask D8 (windows), D9 (p3), D11 (hashing) with the results in hand. Then write the ADRs and plan
the production sessions that follow (a windows-on config version or ADR-0008 superseded and
windows removed; a config version with p3; hash proof per F9), appended to this plan.

User involvement: the three decisions.

✂ **Clear context.**
