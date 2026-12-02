# Fragment detection: harvesting real copied fragments, and the repositories to take them from

Which public repositories supply the real copied-fragment set, by a count of what a
model-free harvest finds in them? On branch `test/copied-fragments`, on top of `b59f5d9`. No
embedding model, no judge, no API call: the harvest is deterministic. This entry decides the
pick only; the set is built, labelled and split in a later entry.

## Question

The backlog entry "Copied fragments are found but not judged duplicates" needs real copied
fragments (runs of statements that are not a whole unit) with a held-out part. Hono cannot
supply them: at run4@20 it has 12 independent function pairs outside its adapter mirror
([2026-11-29-fragment-hash-match](./2026-11-29-fragment-hash-match.md)), and its sweep groups
are units v1 already compares. The rule, set before any count (the effort's decisions D1–D3):

- **Candidates**: permissively licensed (MIT, Apache-2.0, BSD) public TypeScript
  repositories, larger and less tidy than hono, sources under `src` at any depth, pinned by
  tag and commit.
- **What counts** (D2): a duplication is an equal normalised run of at least 4 statements and
  20 named nodes in two different functions, nested and overlapping runs of one function pair
  merged into the longest; dropped when whole on both sides; at most 2 per file pair, by
  seed; duplications that share a function are one group. Edited candidates (D3): two equal
  runs of at least 2 statements in order in one function pair, at most 2 unequal statements
  between them on either side, 20 nodes together; they form an `edited` part if at least 20
  independent ones exist.
- **Mirrors**: a repository whose candidates come mostly from one mirrored or generated tree
  is dropped, or that tree excluded by glob.
- **Pick**: until the picked repositories hold at least 90 independent duplications after
  the cap, so about 60 are held out and at least 30 of those can be expected to be worth
  acting on.

Three readings were settled while counting, after the first counts were seen, and are stated
here so the pick can be checked against them:

1. **Whole statements.** The parser flattens a compound statement into its header and its
   body's statements, so a run can start inside a block or end on an `if` header. Such a run
   cannot be removed and re-added as a patch that still parses (D4), and on the first count
   only about 45% of the picked duplications were whole statements on both sides. Each
   equal run is therefore trimmed to its longest part that is whole statements on both sides
   (brackets balanced, not ending on a header), and kept if that part still has 4 statements
   and 20 nodes; an edited candidate's parts are trimmed the same way and its whole span must
   be balanced. All counts below are after trimming.
2. **Independent** means a group, not a duplication: one copied function can give dozens of
   capped duplications (pixijs has a group of 240), and the held-out split keeps a group
   together, so groups are what the 90 counts.
3. **Pick order**: fewest duplications per group first. Each label then buys the most
   independent evidence, and the set stays small enough to label by hand.

## Arms

One: `experiments/fragment_harvest.py` (SHA-256
`be2420bcc6162d606f515d2bb17802c51cf095ddaf44b2aea9ba193f78159c98`) over each shortlisted
repository, with `config/v1.toml`'s `exclude_globs` and `source_roots` (`src` at any depth).
Its rules are in [the README](../README.md#fragment-harvest).

## Dataset snapshot

The shortlist, each shallow-cloned at its tag into `.cache/targets/`:

| Repository | Tag | Commit | Licence |
|---|---|---|---|
| typeorm | `1.1.3` | `7a2707cb6a956db1e0c9d43e77ed00a324286f51` | MIT |
| mikro-orm | `v7.2.13` | `0b67de86038ebf519f3fd8521f70d07bdbd5390e` | MIT |
| ionic-framework | `v9.0.14` | `0bd039080e1aeafddbde9d050e8a2a3cb6a06465` | MIT |
| typescript-eslint | `v8.74.0` | `5987e7c9768739cda34069ccd381be1d4e173119` | MIT |
| puppeteer | `puppeteer-v25.19.0` | `0e884d76e73b99dc6858c777162fb844e3cd1c82` | Apache-2.0 |
| hoppscotch | `2026.11.1` | `f690151d3f262c97305f87ddf141c6c39699b21e` | MIT |
| mermaid | `mermaid@12.4.1` | `9667c1be1b0735890aa3d2663b4bc3a9cd5be613` | MIT |
| pixijs | `v8.23.0` | `1e707686d00a2a8cd6432b047e56034fc7e7a909` | MIT |

Hono v4.13.19 @ `676c8f8` is context. Only the picked three are pinned in
`experiments/target.py`, so only they are public targets (ADR-0005), and only their candidates
are committed: `runs/2026-12-02-fragment-harvest/<name>.json`. The others were counted from a
scratch script with the same `harvest` function and leave nothing in this tree.

## Config

`config/v1.toml`, `version = "v1"` (the harvest reads only `exclude_globs`, `source_roots`
and the F4 floors). Harvest constants: `RUN` 4, `NODES` 20, `EDIT_RUN` 2, `EDIT_GAP` 2,
`PER_FILE_PAIR` 2, seed 20261121. Exclusions (`fragment_harvest.EXCLUDE`): typeorm
`packages/typeorm/src/driver/**` and `packages/codemod/src/transforms/**`.

## Metrics

Per repository: functions in scope, duplications before and after the cap, groups,
duplications per group, the largest group, edited candidates after the cap (groups), and the
directory pair with the most duplications before the cap.

| Repository | Excluded | Functions | Before cap | Duplications | Groups | Per group | Largest | Edited | Top directory pair |
|---|---|---|---|---|---|---|---|---|---|
| mikro-orm | — | 1565 | 120 | 66 | 40 | 1.65 | 7 | 20 (11) | `core/src/utils` with itself, 30 |
| typeorm | driver, codemod | 604 | 134 | 75 | 35 | 2.14 | 14 | 6 (4) | `src/query-builder` with itself, 67 |
| ionic-framework | — | 1414 | 123 | 108 | 48 | 2.25 | 24 | 9 (7) | action-sheet and alert `animations`, 8 |
| typescript-eslint | — | 1303 | 85 | 71 | 24 | 2.96 | 15 | 9 (4) | `eslint-plugin/src/rules` with itself, 48 |
| puppeteer | — | 840 | 95 | 92 | 31 | 2.97 | 34 | 42 (4) | `puppeteer-core/src/cdp` with itself, 36 |
| hoppscotch | — | 1867 | 779 | 349 | 117 | 2.98 | 84 | 50 (19) | `hoppscotch-backend/src/admin` with itself, 85 |
| mermaid | shapes | 1677 | 292 | 222 | 61 | 3.64 | 78 | 25 (15) | `diagrams/railroad/parser` with itself, 28 |
| pixijs | — | 1683 | 705 | 596 | 70 | 8.51 | 240 | 98 (17) | `src/events` with itself, 37 |
| *typeorm, nothing excluded* | — | 1329 | 2026 | 617 | 81 | 7.62 | 190 | 200 (19) | `codemod/src/transforms/v1` with itself, 229 |
| *mermaid, nothing excluded* | — | 1804 | 630 | 549 | 75 | 7.32 | 295 | 107 (22) | `rendering-elements/shapes` with itself, 335 |
| *hono (context)* | — | 368 | 6 | 6 | 6 | 1.00 | 1 | 0 | hono's adapter mirror, 2 |

**Mirrors.** typeorm, nothing excluded: of its 617 capped duplications, 312 touch the
per-database driver tree (`src/driver/**`, hand-mirrored dialects, like hono's adapters) and
230 the codemods' per-transform template (`codemod/src/transforms/**`); both are excluded.
mermaid: 335 of 630 before the cap are within `rendering-elements/shapes`, one hand-copied
template per shape, so that tree is excluded. No other repository has a tree near half.

**The picked three**, after the cap:

| | typeorm | mikro-orm | ionic-framework | Total |
|---|---|---|---|---|
| Duplications | 75 | 66 | 108 | 249 |
| Groups (independent) | 35 | 40 | 48 | **123** |
| Shape `run` / `inline` | 74 / 1 | 66 / 0 | 107 / 1 | 247 / 2 |
| Form `verbatim` / `renamed` | 18 / 57 | 25 / 41 | 47 / 61 | 90 / 159 |
| Same file | 26 | 21 | 18 | 65 |
| Edited candidates (groups) | 6 (4) | 20 (11) | 9 (7) | **35 (22)** |
| Runs dropped as not whole statements | 260 of 542 | 674 of 938 | 391 of 590 | |

Not harvested, by the rule: copies inside a callback (backlog "Copies nested in a closure");
a callback that is not a unit is one statement, so its body has no runs.

## Decision

**Pick typeorm (driver and codemod trees excluded), mikro-orm and ionic-framework.** In order
of duplications per group, mikro-orm (40 groups) and typeorm (35) give 75, short of 90;
ionic-framework (48) brings the total to 123 groups and 249 duplications. The next by the
same order, if the labels leave fewer than 30 held-out worth cases (D1), are
typescript-eslint, then puppeteer.

**The `edited` part is in**: 35 edited candidates in 22 groups, over D3's 20 either way.

Notes for the set's build:

- `inline` is almost absent (2 of 249): copied fragments in these repositories are runs
  inside larger functions, not small functions inlined whole. The set's shape split is in
  effect `run` only; a patch shape `new` (the whole host function re-added) still tests a
  new function.
- Groups are uneven (largest 24 in ionic-framework); a split by group stratified by
  repository should watch that one group does not fill a part.
- The typeorm exclusions apply to the harvest only. The index of a typeorm base still holds
  the driver tree, so a query-builder case may also match a driver copy of the same code.
