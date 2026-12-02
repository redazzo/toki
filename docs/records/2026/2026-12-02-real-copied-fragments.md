---
kind: record
date: 2026-12-02
status: current
---

# Real copied fragments: a set from public code, a failed search, and statement windows removed

**Date:** 2026-12-02 to 2026-12-03 · **Status:** merged into `main` (PR #39)
**Before it:** [fragment detection](./2026-11-24-fragment-detection.md),
[Track B: copies found but not judged](./2026-11-29-copy-judging.md).

The backlog entry "Copied fragments are found but not judged duplicates" (High) waited for a
set of real copied fragments: runs of statements, copied between functions, that are no whole
unit. Statement windows ([ADR-0008](../../decisions/0008-statement-windows-for-fragments.md))
had been built to find them but kept off, because the judged run on a synthetic set failed and
its plants read as code their hosts had no need for. The work collected a real set from
public code, scored the search on it against a rule written first, and was to judge it next.
The search failed its rule, so nothing was judged: the user decided windows do not work, and
they were removed.

How it works now: search compares units only (the
[pipeline reference](../../reference/diff-check-pipeline.md), stage 4); the harvest, the set
and run-cutting in [`experiments/README.md`](../../../experiments/README.md) ("Fragment
harvest", "Datasets"); the decision in
[ADR-0016](../../decisions/0016-no-statement-windows.md). This record holds what
was built, in what order, and what was decided on the way.

## What was built

One branch for the whole effort (autopilot), cut from `main` at `b59f5d9`. The experiment
work is committed as `1a4e57b`; the removal follows it as a second commit.

| Step | Commit | What |
|---|---|---|
| S0 | — | Analysis and plan. The sweep could not supply fragments: its hono block groups are sub-block units v1 already compares, all in the `p3` prompt sets. Real fragments had to come from statement runs on fresh public repositories |
| S1 | `1a4e57b` | New `experiments/fragment_harvest.py`: a model-free harvest of equal normalised runs (4 statements, 20 named nodes) between functions, trimmed to whole statements, capped per file pair, grouped by shared function; edited candidates by a gapped rule. Eight repositories counted; typeorm (driver and codemod trees excluded), mikro-orm and ionic-framework picked and pinned in `experiments/target.py`: 249 duplications in 123 independent groups, 35 edited candidates ([log](../../../experiments/logs/2026-12-02-fragment-harvest.md)) |
| S2 | `1a4e57b` | New `experiments/fragment_cases.py` and the frozen set `fragments-real-v1`: one synthetic base per repository with every case's copy and control removed, each case's patch re-adding its copy as the run or its whole function; 185 cases (162 duplications, 23 edited), 129 controls; split by group into 120 held out and 65 development, labelled blind, then audited by the user ([log](../../../experiments/logs/2026-12-02-fragment-real-set.md)) |
| S4 | `1a4e57b` | `search_windows` capped added window pairs at `top_k` per new function, best window first; the built check's costs re-run capped and uncapped: identical on hono ([log](../../../experiments/logs/2026-12-02-window-pair-cap.md)) |
| S3 | `1a4e57b` | `runner.ensure_index` reuses a build only through `pipeline.reusable_build`. New `experiments/fragment_real_search.py` scored the search on the set: **the rule failed** ([log](../../../experiments/logs/2026-12-02-fragment-real-search.md)) |
| S5 | — | Skipped: no judge calls were spent |
| S6a | second | [ADR-0016](../../decisions/0016-no-statement-windows.md), Proposed, superseding all six of ADR-0008's decisions; the user accepted it on 2026-12-03 |
| S6b | second | Run-cutting moved out of `model/windows.py` into `experiments/statement_runs.py`; `fragment_harvest.py` and `hash_match.py` import it |
| S6c | second | Search side removed: `search_windows`, `windows_enabled`, `window_threshold` (now refused as unknown keys), `Scores.window`, the delivery rule's window path, the check's `windows` step. The three window runners (`fragment_built_check.py`, `fragment_judged.py`, `fragment_real_search.py`) deleted with their tests; their code stays in git at `1a4e57b`, their logs and outputs in the tree. `is_limit` moved into `sweep_judge.py` |
| S6d | second | Index side removed: `model/windows.py`, `Level.WINDOW`, `IndexInfo.windows` and the `yotadiff index` output's `windows` key; FAISS no longer writes `window` files, ignores them on load and still prunes them. The store's `builds.windows` column is kept, written NULL, so no migration is needed |
| S6e | second | Docs: the pipeline and configuration references, the spec's window lines (back to their wording before ADR-0008), the checking guide, CLAUDE.md, the backlog |
| S7 | second | This record, the backlog, and an index of every experiment log entry ([`experiments/logs/README.md`](../../../experiments/logs/README.md)) |

Tests: `tests/test_fragment_harvest.py` and `tests/test_fragment_cases.py` (the harvest's and
the case build's rules on small fixtures), `tests/test_statement_runs.py` (run-cutting, moved
from `tests/test_windows.py`), a FAISS test that an index saved with window files loads
without them and prunes them; the window tests in the search, prepare, model, group and FAISS
tests went with the code.

## What the set showed

- **Copied fragments in real code are runs inside larger functions.** About half of all equal
  runs straddle a block boundary and were trimmed to whole statements; the `inline` shape (a
  small function's body pasted whole into a larger one) is almost absent (2 of 249). Mirrored
  trees give most matches where they exist (typeorm's per-database drivers, mermaid's
  per-shape templates) and were excluded by glob.
- **The labels.** The user's audit read every held-out case labelled not worth acting on and a
  seeded 10 of the worth ones, and flipped 11, all to worth; 9 of the 11 fall in two groups.
  Held-out duplications labelled worth went from 51 to 62, over the 30 the rule needed.
- **The search.** Over the 162 duplications, survival with windows was 0.603 (76 of 126 after
  36 exclusions, Wilson 0.516–0.684) against a bar of 0.9; v1 alone was 0.595 (75 of 126).
  Windows added one case under the rule. Control cost, added pairs per control patch: typeorm
  1.290 and mikro-orm 1.651, over the limit of 1.0, ionic-framework 0.500.
- **Why search missed.** 34 of the 50 misses were F4 drops: the donor or host function is
  under `min_statements` 5, so it is neither indexed nor checked; in 21 of them the donor spans
  at most 8 lines. The other misses were no right window hit (12) and below the cut (4); the
  cap cut none.
- **Not a size mismatch.** The set was harvested at 4 statements and a window is 5, but the
  run outputs rule that out as the cause (the PR #39 review, recomputed from them):

  | Scored cases | Cases | Found with windows | Found by v1 | F4 drops |
  |---|---|---|---|---|
  | 4 statements | 80 | 37 | 36 | 34 |
  | 5 or more statements | 46 | 39 | 39 | 0 |

  On the 46 cases a window covers in full, windows added nothing over v1. Had windows found
  every miss that is not an F4 drop, survival would be 92 of 126 = 0.73, still under the bar,
  and the cost limit fails on its own on two repositories.
- **What the removal changes for callers.** A config that still sets `windows_enabled` or
  `window_threshold` is now refused (the
  [configuration reference](../../reference/configuration.md) owns the rule); `yotadiff index`
  output loses `windows` and findings lose `scores.window`. No config in this repository
  sets the keys; a config kept elsewhere, such as the first-use trial repository's, should
  drop them.
- **What the harvest leaves out.** A run whose last statement ends a block (an `if`, loop or
  `try` body) does not balance its brackets, since the closing brace lies outside its span,
  so it is trimmed back or dropped (found in the PR #39 review; `experiments/README.md`,
  "Fragment harvest", now says so). It shapes what the set holds; it does not bear on the
  windows decision, which fails on cost alone.

## Decisions taken along the way

The effort's questions lived in its working folder; under autopilot an unanswered one took
its recommendation. The ones that last:

- **Repositories picked by a count, not by name.** Permissively licensed public TypeScript,
  counted with no model, mirrored trees excluded, picked in order of fewest duplications per
  group until 90 independent groups; groups, not duplications, count as independent, since
  the split keeps a group together.
- **One synthetic base per repository.** A base per case cannot share an index, since unit ids
  carry line ranges and the host would match itself; so each repository's pinned commit, with
  every copy and control removed, is indexed once, made reproducibly from a patch in the set.
- **Labels before any score, audited by the user.** One question, worth acting on, written
  blind; the audit read every held-out not-worth label, as the sweep's audit had leaned the
  same way.
- **The window cap landed before the search was scored**, since it changes the pairs search
  hands on.
- **Windows removed, not judged (the user, 2026-12-02).** The rule failed on both survival and
  cost, and windows added one case over v1: a judge pass could not rescue a search that hands
  on almost nothing new. ADR-0016 records it; the user accepted it on 2026-12-03, and ADR-0008 is superseded.
- **Run-cutting moved, not deleted (the user).** The harvest and `hash_match.py` cut runs with
  the product's window code. It moved into `experiments/statement_runs.py`; the harvest
  rebuilt its three output files byte for byte and `fragment_cases.py`, unchanged, rebuilt the
  set's 320 outputs to its manifest's hashes. The two edited scripts no longer match the
  SHA-256 their log entries record, and `experiments/README.md` says so. The experiment work
  was committed first, so the logged bytes are in history.
- **The three window runners deleted (the user).** They no longer type-checked once windows
  went; git holds their code at `1a4e57b`.

## Changes from the plan

- The plan's judged session was skipped, and its removal was cut into five sessions (the ADR,
  run-cutting, the search side, the index side, then the docs) on size.
- The small-function finding became its own effort, planned 2026-12-02 in a separate working
  folder; its evidence is in the backlog's F4 entry.
- The S1–S4 diffs each ran over the session-size guide (675 to 770 lines, most of it logs and
  runners).

## What is left

- Copies in functions under the F4 floor —
  [backlog entry](../../backlog.md#f4-drops-short-re-implementations)
- Copies nested in a closure, which the harvest cannot see —
  [backlog entry](../../backlog.md#copies-nested-in-a-closure)
- Hash proof, on which the set's labels bear —
  [backlog entry](../../backlog.md#prove-copies-by-normalised-hash-before-the-judge)
- A next judge prompt attempt, for which the set's held-out copies are a source —
  [backlog entry](../../backlog.md#verbatim-copies-judged-intentional)
