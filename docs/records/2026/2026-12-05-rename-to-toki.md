---
kind: record
date: 2026-12-05
status: current
---

# The project renamed from yotadiff to toki

**Date:** 2026-12-05 · **Status:** done; S1–S3 merged in PR #46 (`8a42087`), S4 outside the repository;
[ADR-0018](../../decisions/0018-rename-yotadiff-to-toki.md) accepted 2026-12-05
**Design:** [ADR-0018](../../decisions/0018-rename-yotadiff-to-toki.md).

The user chose a new name for the project, toki. At the survey (`00f2615`) the old name was on
909 lines in 202 tracked files, and outside the repository in the GitHub repository, the data
directory, the project folder, an unmerged pages site and one target repository's
`CLAUDE.md`. Two target-repository paths and the data directory were fixed by ADRs, so the
rename needed a decision before the code could move.

How it works now: the [architecture reference](../../reference/architecture.md), the
[pipeline reference](../../reference/diff-check-pipeline.md) and
[ADR-0018](../../decisions/0018-rename-yotadiff-to-toki.md) (the spellings, the paths, no
fallback). This record holds what was renamed, in what order, and what was assumed on the
way. Where a record or an experiment log says yotadiff, it means toki.

## What was built

The effort ran as a multi-session effort under autopilot: S1 to S3 and the close-out on one
branch, landing as one commit; S4, the steps outside the repository, follows the merge.

| Step | Branch | Commit | What |
|---|---|---|---|
| S1 | `refactor/rename-to-toki` | one commit for S1–S3 | [ADR-0018](../../decisions/0018-rename-yotadiff-to-toki.md) (Proposed, accepted by the user at the review) and its index row. It amends ADR-0012 and ADR-0015 (the `.toki/modules.toml` and `.toki/sweep.toml` paths) and also ADR-0014, whose decision 4 names the data directory |
| S2 | `refactor/rename-to-toki` | as S1 | `git mv src/yotadiff src/toki`; the three spellings replaced in `src`, `tests`, `experiments/*.py`, `experiments/configs`, `scripts/`, `config/` and `pyproject.toml` (distribution, console script, import-linter contracts, the `live` marker); `YotadiffError` → `TokiError`; `YOTADIFF_LIVE` → `TOKI_LIVE`; the data home `~/.local/share/toki` in `scripts/review.py` and `experiments/common.py`; `uv lock`. 152 files, +591/−590, 49 of them lockfile lines. `uv run toki --version` works and `yotadiff` no longer exists |
| S3 | `refactor/rename-to-toki` | as S1 | The live docs: `CLAUDE.md`, `README.md`, `docs/README.md`, the guides, the reference docs, the backlog, the definition of done and `experiments/README.md`; ADRs 0001 to 0015 and their index (D3). `docs/guides/upgrading-yotadiff.md` became [upgrading-toki.md](../../guides/upgrading-toki.md), and five links to it or to a renamed backlog anchor were fixed in three records (links only). 34 files, +270/−269 |
| Close-out | `refactor/rename-to-toki` | as S1 | This record, two backlog entries, the project overview's status line |
| S4 | none | none | Moved `~/.local/share/yotadiff` to `~/.local/share/toki` right after the merge, before any review ran (it held one target's data; the new home did not exist yet) |
| S4 | none | none | Renamed the GitHub repository to `redazzo/toki` (`gh repo rename`) and pointed `origin` at `git@github.com:redazzo/toki.git`; GitHub redirects the old URL |
| S4 | none | none | Deleted the pages site (D4): worktree `~/Projects/yotadiff-pages`, branch `docs/pages-site` locally and on `origin`, and its Claude Code project folder |
| S4 | `chore/rename-yotadiff-to-toki` in yotate-video-vault | that repository's own | Its `CLAUDE.md` names `~/Projects/toki/` paths and says toki (5 places) |
| S4 | `docs/rename-to-toki-outside-steps` | this branch | The GitHub URLs in `CLAUDE.md` and the three issue #25 links in the backlog now name `redazzo/toki`; the backlog entry that waited for it removed; S4 added to this record |

Tests: the existing suite, renamed with the package; `scripts/check` passed lint, format,
type-check, boundaries, docs and tests after each session.

## Decisions taken along the way

- **ADRs take the new name; records and experiment logs keep the old one (D3, the user's).**
  ADRs are never edited, but the user asked for them to read toki; ADR-0018 records it as a
  one-off exception. Records and experiment logs are history and keep "yotadiff"; two record
  filenames carry it and stay. ADR-0018's own text keeps the old name where it names it.
- **Keep `toki` though the name is taken on PyPI (D1, assumed).** The project is private and
  installed from source; ADR-0018 records the clash.
- **No fallback for the old names (D2, assumed).** No `.yotadiff/` lookup, no
  `YOTADIFF_LIVE`, no `~/.local/share/yotadiff`, no `yotadiff` command. No repository had a
  `.yotadiff/` folder and the one data directory moves by hand, so a fallback would only
  carry the old name on.
- **The code rename as one session over the size limit (D5, assumed).** About 600 lines in
  150 files, but mechanical, and imports cannot be split across sessions.
- **Delete the unmerged pages site (D4, the user's).** Nothing of it was on `main`; it is
  removed in S4 rather than renamed.

## Changes from the plan

- ADR-0018 amends ADR-0014 as well as 0012 and 0015: its decision 4 names the data directory.
- `experiments/README.md` named the old name and was in no session's list; S3 took it.
- The review of PR #46 found renamed text that hashes pin, and put it back: the experiment
  runner's git identity stays `yotadiff-runner` (the author is part of the base commits
  `fragments-real-v1` records), and the header comments of `config/v1.toml` and
  `experiments/configs/v1-sweep-hono.toml` say yotadiff again, so both keep the SHA-256 the
  logs pin. The spec's hash of `experiments/hash_proof_judge.py` now names its commit, since
  that file's imports had to change. The same review added the ADR amendments and the
  [upgrade steps](../../guides/upgrading-toki.md#across-the-rename-to-toki).
- The GitHub URLs in `CLAUDE.md` and `docs/backlog.md` waited for S4: `redazzo/toki` did not
  exist until the repository was renamed. Records keep their `redazzo/yotadiff` links, which
  GitHub redirects.

## What is left

The last step runs after this record merges, by the user, outside a Claude Code session in the
project folder: move `~/Projects/yotadiff` to `~/Projects/toki`, run `uv sync` there (the
`.venv` holds absolute paths), and move the Claude Code project folder
`~/.claude/projects/-home-redazzo-Projects-yotadiff` to `-home-redazzo-Projects-toki`. The
move gives toki's own data directory a new `<hash>`, which the
[upgrade guide](../../guides/upgrading-toki.md#across-the-rename-to-toki) covers.

- Publishing under the name `toki` —
  [backlog entry](../../backlog.md#toki-is-taken-on-pypi)
