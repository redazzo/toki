# Findings

Source of truth for why each task exists. Verify a cited line before editing it; code moves.
Gathered in S0 (2026-12-03) by three read-only agents (docs, experiments, product code);
H16–H26 added 2026-12-03 from the review of the plan (PR #41, closed unmerged).

IDs are H1, H2, … so they do not collide with the spec's F-requirements: "F4" in these files
always means the spec's F4 (the noise floor).

## Evidence base and its limits

**H1 — Every copies set is hash-built, so hash recall on it grades itself (high).**
partial-v1 (`experiments/partial_clones.py:1-12`) and fragments-v1 (`experiments/fragments.py:1-24`)
are verbatim plants whose donors were picked for a unique fingerprint (`unique_by_fingerprint`):
recall there is near-certain by construction, misses come only from segmentation. fragments-real-v1
was harvested by the run4@20 hash rule itself (harvest log :17-24, `experiments/README.md:748-751`);
its held-out two thirds (120 of 185 cases) do not fix that, and its 23 `edited` cases are seeded from equal 2-runs.
Not hash-seeded: fragments-v2 (267 synthetic edits), reimpl-v1/v2 (LLM re-implementations, good
negatives), issue #25 (one real miss), the private repo's step-1 hand reads (counts only).
No set measures copies under 4 statements (`docs/backlog.md:995-1004`). What fragments-real-v1
*can* serve: worth labels (95 worth / 67 not, by form and size) to test the judge, not recall.

**H2 — Worth tracks form and size but does not decide it (high).** Record
`docs/records/2026/2026-12-03-copies-in-small-functions.md:72-74`: verbatim 20–39 named nodes
0.61, 40–59 0.75, 60+ 1.00; renamed 0.29, 0.59, 0.92. Floor 4 found 29 of 34 drops and all 14
worth ones, but `p1` made 2 of 14 actionable (:51-65). Labels are the session's own, kinds from
the same act (:68-71), the sheet was not fully blind (judged log :143-147), and 4 of 12 set-asides
flipped in the user's audit, so "`p1` is wrong about short copies" is likely, not settled (:166).
Held-out reasons were kept unread for a later prompt (judged log :57-58).

**H3 — Wording alone moved short copies to `not_similar`, not to actionable (high).** p2
(`experiments/logs/2026-11-24-judge-prompt-p2.md:86-100`) made more wrong pairs actionable too;
p3 (`experiments/logs/2026-12-02-judge-prompt-p3.md:155-182`) moved hono's 16/18 `intentional`
to 17 `not_similar`. The hash fact is a new lever, not more wording (`docs/backlog.md:263-273`).

**H4 — Collision evidence is thin and mostly one mirror (high).** run4@20 on hono only:
0.425 other pairs a patch, 176 of 243 from hono's adapter mirror, ~0.12 without it; 57 patches
carry all of them (`experiments/logs/2026-11-29-fragment-hash-match.md:202-208`). 15 of 20
collision samples were mirror pairs; the mirror-free re-draw script was not committed; only 12
independent pairs outside the mirror, 4 borderline (:144-186). The log asks for a larger repo
first (:223-227). Controls are weak evidence by construction (:209-212). `Index.pairs` keeps no
match location (`experiments/hash_match.py:96-108`), so pairs cannot be classified after the run.

**H5 — Pre-registration is a convention, and it has drifted (medium).** `experiments/README.md:960-974`
asks for the question and rule before the run; logs record script SHA-256s, but `hash_match.py`
and `floor_sweep.py` no longer match their logged hashes (README :770-773, 902-906). Any rerun
freezes fresh hashes in the log before running.

## Product code

**H6 — One hash cannot tell verbatim from renamed (high).** `code_fingerprint`
(`src/yotadiff/model/fingerprint.py:13-16`) hashes `prepare`'s normalised text: identifiers
numbered by first use, literals to their type, comments dropped (`src/yotadiff/stages/prepare.py:40-43,61-66`).
A rename or a literal change gives the same hash. `verdict_key` (`fingerprint.py:26-35`) hashes
raw code, layout and comments included. A verbatim tier needs a second hash over raw token text.

**H7 — Fingerprints exist only above F4's floor, and are not looked up (high).** `prepare`
filters (`Config.is_noise`, `src/yotadiff/model/config.py:164-177`: statement count, defaults 5
and 3) before it normalises (`prepare.py:29`), so sub-floor units get no fingerprint and are not
persisted (`src/yotadiff/pipeline.py:181-244`). The store keeps units as JSON
(`src/yotadiff/adapters/sqlite_store.py:115-118`, `SCHEMA_VERSION=4` at :51) with no fingerprint
column; the `Store` port has only `get_units(ids)` (`src/yotadiff/ports/store.py:22-78`). Needs:
split normalise from filter, a fingerprint column and index, a port lookup, schema 5, the fake.

**H8 — The delivery rule fails any pair under the cosine bar (high).** `failed_delivery_conditions`
(`src/yotadiff/stages/merge_emit.py:282-307`, cosine at :295-296); spec delivery rule
`docs/specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md:88-96` (:91 "above the tuned embedding score"). A hash pair
"whatever its cosine" would be logged and never delivered: a spec change (N1).

**H9 — Pairs carry a cosine and no provenance (medium).** `Pair` (`src/yotadiff/model/findings.py:151-189`),
`Scores` (:93-100) and `Finding` (:191-233) have no "proved by hash" field; search builds pairs
only from cosine top-k cut at `embedding_threshold` (`src/yotadiff/stages/search.py:72-73,92`).
A sub-floor unit has no vector, so a hash pair may have no cosine: `Scores.embedding_cosine`
may need to become optional, which touches merge's tie-break (`merge_emit.py:343-356`).

**H10 — Telling the judge needs a prompt version (high).** The request is built in
`request_text` (`src/yotadiff/adapters/claude_judge.py:336-351`); `p1` at :46-94, "real and
substantial" at :71-72 (repeated in p2 :130, p3 :201). A change needs a new prompt version and
`Config.prompt_version` (checked at `src/yotadiff/stages/judge.py:101`, keys the verdict cache at
`config.py:186`). `floor_judged` judges through `ClaudeCliJudge` via `prompt_check._ask`, not
`experiments/llm.py`, so testing a variant either adds a package prompt version or goes through
`llm.py` on public targets (ADR-0014).

**H11 — The sweep already groups equal fingerprints (medium).** `group._copy_groups`
(`src/yotadiff/stages/group.py:159-171`), floor `sweep_copy_nodes = 20`, only above F4
(`group.py:55-59`); its pairs go to the judge untold. ADR-0015 :138-139: "a judge-free path waits
for proof by normalised hash". Reuse its node-floor precedent; changing the sweep is out of scope.

**H12 — Node counts are already there (low).** The parser fills `StatementNode.nodes`
(`src/yotadiff/adapters/ts_parser.py:304-308,336-343`), the store persists them, `named_nodes`
sums them (`src/yotadiff/model/units.py:203-212`) and raises on old builds. Cost ~10% of parse
time (`docs/backlog.md:291-295`), already paid. Making the field required rides schema 5.

**H13 — Statement runs are not a product concept (medium).** ADR-0016 removed windows;
`experiments/statement_runs.py:18-47` cuts runs from functions only, flat, stride 1; callbacks
that are not units yield no runs (11 partial-v1 plants). ADR-0016 decision 4 leaves exact
normalised matching open and asks for its own ADR when built.

**H14 — Stale docstring (low, trivial side-fix).** `prepare.py:5` says the verdict cache keys on
the fingerprint; it keys on `verdict_key` (`suppress.py:68`). `fingerprint.py:1-2` is right.

## Scope context

**H15 — The within-file form (issue #25) is a different size class (medium).** Its copies are
one statement in functions of 1–4 statements (`docs/backlog.md:968-993`); the entry chooses
option (b), out of scope, until a second miss (:978-979).

## From the plan review (PR #41)

**H16 — A unit hash may reach under a fifth of the motivating copies (high).** fragments-real-v1's
duplications are equal *runs* inside larger functions; the harvest drops whole-function matches
(`experiments/fragment_harvest.py`, `Side.whole`, `Match.shape`). The reviewer's rough count
(run within 3 lines of the function on both sides, signatures not compared): 27 of 162, 11 worth
and 16 not, an upper bound. A unit hash includes the whole unit, so it pairs only equal units.
Units-only scope (old D1) could pass S1 with near-zero yield. Note for S1: the run arm's yield
on this set is high by construction (H1); its open questions are cost and the judge.

**H17 — Hash lookups must honour `excluded` (high).** `search` passes `DiffUnits.excluded` to
the index (`src/yotadiff/stages/search.py:36,43-45,63`) so a modified unit never matches its own
base version. A rename or literal edit keeps the normalised hash, so a hash lookup without it
pairs a unit with its own past, and a moved unit with its old place. The same-file overlap rule
and the level rule (function to function, block to block) must be stated for hash pairs too.

**H18 — Vectorless units break `embed`, `search` and `suppress` (high).** `embed` and `search`
expect one vector row per unit (`_check_rows`); `suppress` measures drift from vectors and raises
`StageError` without one (`src/yotadiff/stages/suppress.py:53-54`), failing the check open; the
`suppressions` table has `NOT NULL` vector columns. The check path, not only `index`, needs the
split between embedded and hash-only units.

**H19 — A proven pair's suppression key covers its whole bucket (medium).** `Pair.key` is built
from both fingerprints (`src/yotadiff/model/findings.py:180-183`); for a proven pair they are
equal, so one entry would suppress every pair in the bucket, later copies too. Nothing writes the
list today, so this is a design note.

**H20 — Proven pairs know their ranges, and old copies get re-flagged (medium).** Ranges of a
proven pair are known (whole unit, or the run's lines), so the judge need not be asked; today
`ranges_missing` can drop an actionable pair with no ranges. A `modified` unit with a whole-unit
range always passes the changed-lines check, so a small edit to an existing copy is flagged
(backlog, "A small edit flags duplication that was already there"); comparing the base version's
hash is cheap.

**H21 — Cost is judge calls, and hash pairs have no cap (high).** `config/v1.toml` says the time
is "almost all of it sequential judge calls". Hash pairs skip `top_k`; a fingerprint shared by n
units gives n judge calls for one diff unit. Mirrors are real cost in the product (176 of 243
other pairs on hono). S1 measures hash pairs a patch with mirrors in, and the spread of bucket
sizes; the spec states a cap.

**H22 — The backlog rules out `not_similar` for a verbatim copy (high).** `docs/backlog.md:263-273`:
"`not_similar` stays for every pair" in general, but "for a verbatim copy (equal text),
`not_similar` is ruled out as fact; for a copy equal only after normalisation it stays a valid
answer". The first draft of D3, D8, the spec and A5 kept it for every pair and called that the
backlog's proposal. Keeping it is a departure, to be tested (S2), not assumed.

**H23 — The findings JSON is a contract (medium-high).** A `proof` field and a nullable
`embedding_cosine` change the finding object for every reader (`scripts/review.py`, the plugin)
and the spec's finding object; "output unchanged" holds only for the existing fields.

**H24 — Config versions and prompt text (medium-high).** A changed value under one config
version breaks N4, and a config on `main` between sessions that S2 never tested (hash pairs judged
by untold `p1`) should not exist. If `p4`'s system text differs from `p1`'s, every cosine pair is
judged under a new prompt that S2 did not test.

**H25 — `named_nodes` leaves out signatures (low).** It sums statement nodes
(`src/yotadiff/model/units.py:203-212`): the signature is not counted, and a unit with no
statement nodes counts 0. S1 checks what that leaves out.

**H26 — The backlog's "Before building hash proof" list (medium).** `docs/backlog.md:286-334`.
Taken here: split normalise from filter (S4), `StatementNode.nodes` required behind schema 5
(S5), runs over sub-blocks (an S1 arm), `hash_match` v2 fixes and committed pre-registration
(S1, S2), the shared judging loop, `majority` and `is_limit` (S2, which reuses that loop).
Left in the backlog: folding the node count into the parser's `_tokens` walk (a speed-up, no
behaviour), and the other floor-runner fixes (`draw` pool, sheet headings, rounded figures,
`search_function`/`open_harness`/`check_manifest` sharing), which no session here touches.
