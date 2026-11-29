# Log

## 2026-11-29 — S0: analysis and planning

- Three read-only agents covered the fragment sets and judged run, the judge prompts and
  `intentional`, and normalised-hash matching. Findings B1–B9 (first named F1–F9) in `findings.md`.
- Found a production bug on the way: the verdict cache ignores the prompt version (B6).
- Wrote `plan.md` (S1–S8) and `decisions.md` (Q1–Q13, first named D1–D13). PR #28 (Track A) still open.
- Next: S1, after approval.

## 2026-11-29 — S0: PR #29 review addressed

- Merged `main` after PR #28; none of the cited files changed, so the findings' lines hold.
- Renamed findings to B1–B9 and decisions to Q1–Q13, clear of the spec's F-numbers and phase
  0's D-numbers.
- B6 reframed: the cache key is the spec's (N4); what is missing is a guard on its version
  rule. Q1 now offers the judge-identity key or a config digest. S1 is off the critical path:
  no experiment reads the verdict cache, so S5 and S7 no longer need it.
- S7 now needs a stated hypothesis for p3 against p2, adds p2 and a second p1 arm, and takes
  its noise margin from p1 against p1. Q7's budget is redone (and B3's time figure fixed).
- S4 fixes three disjoint parts and a minimum kept count, and logs rejections by reason; S6
  labels before reading verdicts, adds fresh short blocks, and checks `prompt_check`'s stores
  first; S5–S7 share one frozen build. Q5 notes the `high` delivery rule; Q6 adds a sample of
  clear labels for review. S3's dataset parameters moved to S5.
- Answered Q10 (autopilot off) and Q12 (moot: #28 merged).
- Next: S2 (or S1), after the PR merges.

## 2026-11-29 — S1: verdict cache guarded against judge changes

- Branch `fix/verdict-cache-judge-identity`. Q1 answered (a). S0 marked done (PR #29 merged).
- `Config.verdict_cache_version` = version joined with prompt version, backend, model,
  effort, and whether alignment supplies the ranges; stages 5 and 7 cache under it. No schema
  change: the `config_version` column carries it.
- Experiments that read stores the pipeline writes (`judge_check`, `e2_verdicts`,
  `threshold_sweep`) moved to the new key. `cached_judged_check` reads its pinned phase-0
  stores under the plain version but keys its in-memory store (which stage 7 writes during
  replay) under the new one; the review caught that `attach` read it under the old key, so a
  pair judged in the fresh arm would have been judged again in the cached arm.
- Surprise: three `test_suppress` tests put verdicts under `KEY` (the pair fingerprint), not
  the verdict key, so "not reused" passed vacuously; now use `_pair().verdict_key`.
- Docs: spec N4 and stage 5, configuration "Versions", pipeline reference, three backlog entries.
- Next: S2 (or S3; both need none).

## 2026-11-29 — S1: PR #30 review addressed

- Port and adapters: verdict parameters renamed `verdict_key`, `cache_version`, so passing
  `config.version` no longer reads naturally.
- `verdict_cache_version` is a JSON list, so no field's text can fake a split.
- `cached_judged_check`: `seed_verdicts` extracted (reads the new key first, then the plain
  version) and tested with `attach`; `attach` takes the `Config`, so its key cannot drift.
- `e2_verdicts.require_judged`: `e2_verdicts` and `judge_check` raise when no captured pair
  has a verdict, as `threshold_sweep` already did.
- `experiments/common.stored_verdict`: all four readers try the new key, then the plain
  version. Safe because each store is known to be judged under the same config (`data_dir`
  hashes every setting; `logged_dir` checks). The second review pass asked for it.
- Docs: upgrade guide (slow first check, dead rows), configuration (what the identity leaves
  out), changing-the-configuration wording, backlog wording.
- Not changed: events/findings still carry only the version (review item 4, deferred to the
  backlog's config-digest entry, as the review agreed). No ADR (review item 7 agreed).

## 2026-11-29 — S2: normalised-hash matches measured

- Branch `test/hash-match-measure`. Q2: the user asked why token floors, then chose a real
  node count; declined splitting the parser change into its own session (about 500 lines).
- Parser: `StatementNode.nodes` (named nodes wholly inside a statement, comments out; a
  compound header counts only its own). Stored in the units JSON; old rows read `None`.
  `statement_windows` gained `size` and `whole` for the runner; pipeline unchanged.
- `experiments/hash_match.py` and log `2026-11-29-fragment-hash-match` (rule written first,
  script hashed before the one 52-second run). Outcome: **feasible at run4@20**; rules 1–3
  pass for run4–8 at 20 and run6–8 at 30; no arm at 50.
- Surprises: hono mirrors its adapters (`adapters/<x>/src` and `src/adapter/<x>`), which fill
  11–18 of every 20-pair collision sample, so rule 4 is weak evidence; a throwaway sample
  without the mirror was also 20/20 copies. Runs miss code in callbacks that are not units
  (11 `partial-v1` plants); the unit arm finds them. Insert/delete edits lose about half.
- Next: S3 (needs none). S8 reads this log for Q11.

## 2026-11-29 — S2: PR #31 review addressed

- Log corrected before merge: `partial-v1` at run4@20 is 61/67 (0.91) and run5@20 43/47, not
  62/67 and 44/47 (`p037` found but not eligible; the rule always used 0.910, so no outcome
  changed). Added: the eligibility note, the second sample's pair list, whole-set labels of
  the 12 function pairs outside the mirror (8 copies, 4 borderline), the review's re-run
  breakdown of other pairs (mostly the mirror, about 0.12 a patch without it), and a reading
  that rule 1 tests little for exact hashing. Decision now asks the gate for a second repository.
- Q2's row in `decisions.md` rendered no answer (`||`); fixed.
- Not changed, since the files are hashed for the logged run: `hash_match`'s eligibility,
  pair locations and `sets` parameter, and the parser's second walk. On the ledger.

## 2026-11-29 — S3: inline-fragment generator

- Branch `test/fragment-inline-generator`. Q3: LLM inlining; Q4: Claude reviews all, the user
  spot-checks 10 (both user, 2026-11-29).
- `experiments/fragment_inline.py`: donors (F4, 5–15 statements, no F4 sub-block, unique
  fingerprint, drawn by `select_seeds.select`), host by `reimplement.neighbour` (same module),
  one blind call (prompt v1, answer with a `purpose` sentence for S4's review), appended by
  `reimplement.append`/`planted_unit`. Copied run: `difflib` over token keys (identifiers as
  one kind, literals by type), a statement copied at >= 0.8 of its tokens aligned, longest
  consecutive stretch. Rejections counted: `no_host`, `no_unit`, `calls_donor`, `short_run`
  (< 5), `whole_function`. Reuses `reimplement`'s `Cache`, `append`, `planted_unit`,
  `neighbour`, `similarity`; not its `make_case`, which is the describe/re-implement protocol.
- Tests with a scripted model (8). README dataset entry. No generation run (S4).
- Surprise: only **81 donors** pass the rules at the pinned commit (196 before the no-sub-block
  rule; `jsx` 25 of them), short of S4's ~140 kept cases. Added Q14 for S4 (recommend dropping
  the sub-block rule and reporting `sub_blocks` = 0 apart).
- Review: `/simplify` (rejections derived from `failed`, statement tokens computed once, a
  tuple for plans; `reimplement._answer` made public as `ask_answer` and `files_by_module`
  split out, both pure moves); skipped a shared `run_plans` with `reimplement.generate` (the
  script behind `reimpl-v2`). Design read and `/code-review`: none.
- Next: S4 (ask Q14 first).

## 2026-11-29 — S3: PR #32 review addressed

- The four important findings fixed in `fragment_inline.py`, before any dataset (still v1):
  - `--limit 0` passed the `--out` guard and wrote an empty dataset over the default
    directory. A limit is now 1 or more, and any limit needs `--out`.
  - `calls_donor` matched every identifier token with the donor's name, so a property
    (`c.env`), an object key, a local of that name or an import's module path counted as a
    call: 4 of 81 donors could never give a case. It now counts a free name, an imported
    binding, or the new function taking the name; `fragment_edits` (`declared`, `_entries`,
    `_bind`) finds the locals and the new function's parameters.
    With a scripted verbatim copy 80 of 81 donors are kept (was 77); `isOldBunVersion`
    assigns to itself and stays rejected.
  - `planted` and `original` stopped at the run's last statement, one line before the brace
    of a block the run closes, so `sub_blocks` missed that block (12 of 81 donors end in a
    block). Both now run through the braces that close a block opened inside them.
  - A comment naming the donor was kept. New rejection `mentions_donor`: the name as a word
    in the new function's code outside its tokens or in the appended lines outside it.
    Strings are not read: 5 donors hold their own name in one (`'style'`, `'title'`, `'env'`).
- Tests: 22 (was 8).
- Review: `/simplify` (`_closed` returns the whole range; parameters and same-line comments
  covered); skipped a tree-sitter walk in `experiments/` for the name test (a second parser
  set-up outside the port; on the ledger).
- Not changed: the review's two nits and the limits left in `names_donor`. On the ledger.
- Second pass (another session, on top of the commit above): the review's other points.
  `no_host` entries carry a `detail` (the module); `detail` no longer repeats the reason;
  `no_host` and `error` are named in the docstring and README; new `method` key on cases and
  `failed`, so S4 can split rejections by it (broad point 3); README "Selection effect"
  names the prompt (near-verbatim by instruction) beside the floor (broad point 2; S5's rule
  should too, on the ledger). Tests 24. That session had fixed the same four findings in
  parallel before this commit landed; its version was dropped in favour of this one (its
  brace counting and `mentions_donor` are better), keeping only what this one lacked.
- Session size: S3 went over the ~400-line guide (about 520 lines outside `.sessions/` at
  first, more after the review). Claude kept it as one session rather than splitting off S3b,
  without asking the user. Recorded here at the review's request.

## 2026-11-29 — S4: fragments-inline, not frozen; effort stops

- Branch `test/fragments-inline-v1`. Q14 (b): donors may hold a sub-block (pool 196, 81 clean).
- Generator: `--review` file (reason `review`), seeded `part` per case (in_sample 30, labels 50,
  held_out the rest; 20/40 when 120–139 kept), the whole pool drawn. Rule written first in log
  `2026-11-29-fragment-inline-v1`.
- v1: 80 kept of 196, not frozen. 71 of 92 `short_run` answers copied >= 80% of the donor but
  nested it in a closure/callback or edited a statement mid-run. Q15: prompt v2 (copy in the
  function's own body), one-gap run (`GAP`, key `edited`), `whole_function` by span.
- v2 (log `2026-11-29-fragment-inline-v2`, rule written first): 126 kept, review dropped 32
  (26 nothing the host needs, 2 copy feeds nothing, 4 would not run: 3 bad import paths found
  by a mechanical check); 94 left, not frozen. Pre-review dataset removed; review file kept.
- Q16: the user stopped the effort and moved to the sweep design. Surprise: the realism
  problem is structural: a random host forces the model to invent a purpose.
- Next: close-out (docs-only), then the sweep as a new effort.

## 2026-11-29 — Close-out

- Branch `docs/track-b-close-out` (docs, `experiments/README.md` and this folder). Record `docs/records/2026/2026-11-29-copy-judging.md`
  (records index regenerated). Backlog: the two High entries and "Prove copies by normalised
  hash" now trigger on real copies from the sweep's step 1; the hash measurement is marked done
  with its result; new parts "Copies nested in a closure" and "Before building hash proof", new
  entry "`fragment_inline` before it is run again". `experiments/README.md` links the record.
- Every ledger row is `done` or `none`. S1–S4 doc rows re-read against the code; renames
  grepped: no stale hit.
- Left for the user: commit and PR; then delete this folder in a commit of its own (asked);
  the sweep as a new effort (`docs/backlog/sweep-design.md`, step 1).
