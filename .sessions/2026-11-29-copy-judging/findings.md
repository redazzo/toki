# Findings

Source of truth for why each task exists. Verify a cited line before editing it; code moves.
Gathered 2026-11-29 on `main` (`d1b0bf3`; PR #28, Track A, not yet merged).

## Why planted fragments fail the judge

**F1 — the fragment sets are unrealistic (high).** fragments-v1 (`experiments/fragments.py`,
205 cases + 205 controls, hono 676c8f80, seed 20261121) plants a donor run in a host forced to
be in a *different module* (`fragments.py:367-369`), after its first simple statement
(`partial_clones.py:68-80,97-110`); the only check is that it parses (`fragments.py:238`).
fragments-v2 (`fragment_edits.py`) is 267 synthetic edits of 60 v1 bases; partial-v1
(`partial_clones.py`) plants loop/if blocks in unrelated functions. The judged run
(`experiments/logs/2026-11-25-fragment-judged.md`, rule D26 `:14-16`) failed (a): 0/60 plants
actionable at high confidence; 117/141 plant calls `not_similar`, 24 actionable at medium.
Reasons (`:87-97`): "stray", "pasted by mistake", variables the host lacks, unreachable code.
Search was not the problem: 56/60 found by windows or v1. So whether the judge finds a fragment
that belongs in its host is unknown (ADR-0008 `:77-79`).

**F2 — a realistic set can be generated with existing tooling (high).** History mining needs a
full clone (target is `--depth 1`, `experiments/target.py:48`) and a per-commit base the runner
does not support; good later as a small confirmation set. An LLM-inlining set fits now:
`experiments/llm.py:41-99` (`make_ask`, CLI or API, public pinned code only, ADR-0003) and
`experiments/reimplement.py` as the template (versioned PROMPTS `:152-165`, prompt-sha cache
`:253-279`, `make_case` `:286-335`, locating the planted unit `:206-245`, `similarity` `:247`,
4-job pool). New: a prompt giving a donor function and a host file, asking for a new function
that needs the donor's behaviour but writes it inline (no call/import); locate the copied run
by token alignment to the donor; reject answers that call the donor or whose aligned run is
under 5 statements (window size). Donors: ~120 functions of 5–15 statements, no F4 sub-block,
unique fingerprint, stratified by module (`select_seeds.py:76-88`). Hosts: a file in a module
that plausibly needs the logic. Held-out: seeded split stated in the log before any verdict.

**F3 — fragment scripts hardcode their datasets (medium).** `fragment_judged.py` and
`fragment_built_check.py` fix fragments-v1/v2 (`fb.SETS :35`, `fr.DATASET :60`);
`fragment_retrieval.py` takes `--dataset` (`:399-402`). `is_right` (`runner.py:177-183`)
needs only original/planted, so the standard case format works. Judged cost: 3 calls a pair,
~4.5 s a call on the CLI judge (subscription), e.g. 570 calls ≈ 40 min at 4 workers.

## Why verbatim copies are judged `intentional`

**F4 — p1's conservative clause, not its `intentional` definition, dismisses short copies
(high).** Prompts live in `src/yotadiff/adapters/claude_judge.py:45-163` (`_PROMPTS`; p1
`:46-97`, p2 `:101-162`, `PROMPT_VERSION` `:43`); `Config.prompt_version` (`model/config.py:120`),
`config/v1.toml:72-77` (cli, Sonnet 5.5, p1, medium). The judge's reasons on p012, p045, p047
(`experiments/logs/runs/2026-11-23-phase1-thresholds-and-judge/pairs.json`) all cite size and
coupling ("tiny", "only three lines … would tie those two modules together") — p1's "when in
doubt" rule (`claude_judge.py:70-75`). p2 changed `intentional` (`:119-124`) and added a
copy rule (`:134-140`); it fixed right pairs (15→20 of 20) but flagged a sibling loop with an
extra condition (p019), which its own text calls "not a copy", so it failed its rule
(`experiments/logs/2026-11-24-judge-prompt-p2.md:69-92`). That held-out set is now seen.

**F5 — wrong pairs are unlabelled, so precision readings are coin flips (medium).**
`prompt_check.py` (CALLS=3, CAP=400, HELD_OUT=20, MIN_COSINE=0.65 `:38-42`; partial-v1
hardwired `:244`; held-out by `held_out_cases` `:45-48`) counts "wrong" as any pair outside
ground truth; the 3 wrong pairs p1 flags are same-named adapter methods, possibly real
duplicates. No labels file or tool exists; related backlog entry "A precision ground truth for
the re-implementation sets". p1 alone split on 8 of 20 right pairs, so 3 calls a pair is thin.

**F6 — the verdict cache ignores the prompt (medium, production bug).** Cached verdicts key on
`(verdict_key, config.version)` (`adapters/sqlite_store.py:65-70,248-254`;
`stages/judge.py:95`; `stages/suppress.py:69`); `verdict_key` hashes both units' exact code
(`model/fingerprint.py:24-32`). `prompt_version`, `judge_model` and `judge_effort` are not in
the key: changing `prompt_version` under the same `version` reuses p1's verdicts. Only the
Config docstring rule protects it (`config.py:85`). Experiments are safe (data dirs hash the
full config).

## Proving copies by hash

**F7 — the normalised fingerprint exists and is stored, but nothing searches by it (medium).**
`stages/prepare.py:33-48,62-67`: identifiers → `ID1..n` by first use, literals → type,
comments dropped, layout ignored; SHA-256 via `model/fingerprint.py:12-15`. Stored per unit in
the units JSON (`model/units.py:101`; `sqlite_store.py:405,423`), windows included; no lookup
by fingerprint (`get_units` by id, `:200-212`). Read only by suppression and finding ids.

**F8 — offline measurement is cheap and has prior art (medium).** `experiments/fragment_options.py`
arm (d) already does exact normalised windows (width 5, stride 1; `:102-105,133-144,168-172`;
`logs/2026-11-24-fragment-options.md`: 56/60, 154/165, wrong 0). Reuse
`fragment_retrieval.Harness` (`:183-243`), `runner.load_dataset`/`is_right`,
`common.load_target_units`/`unique_by_fingerprint` (`common.py:36-52`). Caveat: partial-v1 and
fragments-v1 plant verbatim copies (partial-v1 donors chosen for unique fingerprints,
`partial_clones.py:57-60`), so recall is near-certain; the informative numbers are wrong pairs
(controls, and equal-hash collisions among hono's own units and runs at each floor) and the
edited set's limit. `Unit.statements` is flattened, not siblings (`ts_parser.py:575-600`), so
runs can cross blocks; no node count exists anywhere — use a token-count floor as a stand-in.
~250 script lines + tests, one session.

**F9 — production hashing is a design change (high).** ADR-0008 rejected "exact normalised
matching" (`0008:35-36,62-63`: 53% vs 83%); making a hash match proof of copying needs a new
ADR, and changing what the judge is told changes findings (N1, spec). Unit-level hash pairs need
no schema change (fingerprint already stored); runs need either an in-memory scan of the build
or an additive schema 5 table (no build drop). ~600–900 lines over several sessions. Issue #25
is not helped while F4 drops functions under 5 statements.
