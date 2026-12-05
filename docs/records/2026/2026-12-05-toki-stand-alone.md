---
kind: record
date: 2026-12-05
status: current
---

# toki made a tool of its own: installable, with its own review command and session hook

**Date:** 2026-12-05 · **Status:** merged from pull request #48 on 2026-12-05, after its
review findings were fixed (Review, below). The steps after the merge are done: the tool is
installed, the trial repository switched to it and run once, and `v0.1.0` tagged on
2026-12-06. Its first run on real work there is open
([backlog](../../backlog.md#run-the-installed-toki-check-end-to-end-in-the-trial-repository)).
[ADR-0019](../../decisions/0019-toki-review-is-a-command-in-the-package.md),
[ADR-0020](../../decisions/0020-judge-clearance-names-no-harness.md) and an amendment to
[ADR-0018](../../decisions/0018-rename-yotadiff-to-toki.md) were written under autopilot;
the user confirmed them at the review.
**Design:** [ADR-0019](../../decisions/0019-toki-review-is-a-command-in-the-package.md) and
[ADR-0020](../../decisions/0020-judge-clearance-names-no-harness.md). **Before it:**
[the rename to toki](./2026-12-05-rename-to-toki.md).

toki worked only from a checkout of this repository, called itself a part of the Yotamake
harness, and planned to reach coding sessions through the Yotamake plugin. The user asked
for a tool of its own: installed with one command from its git repository (private, no
PyPI release), run in any repository, and hooked into a coding session by an instruction
it prints itself. How this repository is developed did not change: it keeps the Yotamake
plugin and `scripts/check`.

How it works now: the [install guide](../../guides/installing-toki.md); the
[checking guide](../../guides/checking-a-diff.md) (`toki review`, adding the check to a
repository); the [pipeline reference](../../reference/diff-check-pipeline.md) (Composition:
`toki review` and `toki instructions`; the `files` adapter); the
[architecture reference](../../reference/architecture.md) (layers, package data, code
egress); and the [configuration reference](../../reference/configuration.md) (Versions,
The TOML file). This record holds what was built, in what order, and what was assumed on
the way.

## What was built

The effort ran as a multi-session effort under autopilot, every session on one branch,
landing as one change. The sessions are in the order they ran.

| Step | Branch | Commit | What |
|---|---|---|---|
| S1 | `feat/standalone` | one change for the effort | [ADR-0019](../../decisions/0019-toki-review-is-a-command-in-the-package.md) (`toki review` is a command in the package, its I/O in an adapter module; supersedes ADR-0011, amends ADR-0001 and ADR-0002) and [ADR-0020](../../decisions/0020-judge-clearance-names-no-harness.md) (the judges' clearance names no harness; amends ADR-0007), before any code moved. Dated amendments on ADR-0002 and ADR-0007; ADR-0011 marked superseded |
| S2 | as S1 | as S1 | `config/*.toml` moved to `src/toki/configs/` as package data, so a wheel holds them. `--config` of `index`, `check` and `sweep` takes a shipped config's name (`v2`) or a path (`load_config_named` in `adapters/files.py`); an unknown name exits 2 and lists the names shipped. Without `--config` the commands run under `v2`, not the built-in `v0`; `Config`'s own defaults stay `v0`. About 36 files, mostly one-line path edits |
| S3 | as S1 | as S1 | `scripts/review.py` (566 lines) moved into the package: the order of steps, the printed text and the tally in `src/toki/review.py`; every git call, the snapshot commit, the lock and the run folders in `src/toki/adapters/review_home.py`, with no port. `cli.py` gains `review` and hands `review.run` its own `main`, so `review.py` imports neither `cli.py` nor `pipeline.py`. Import layers `cli > pipeline \| review > adapters \| stages > ports > model`. `toki review --config` takes a name or a path. The script is left as a shim that only calls the command (deleted at the review). A wheel test (`tests/test_wheel.py`) |
| S3b | as S1 | as S1 | Two one-line reports. No branch named by `--main`: the run still fails open at `git` with no run saved, and now says that nothing was checked and to name the branch with `--main`. No file under a `source_roots` directory at any depth: a warning, printed and saved in the run's `warnings`; the check still runs |
| S2b | as S1 | as S1 | torch and transformers became core dependencies; the `toki[models]` extra S2 had built was dropped, and the `models` dependency group kept, empty, so the old commands still work. One `INSTALL_HINT` for both embedders: a missing package means a broken install, and the message gives the reinstall command. Tests marked `models` skip unless their model's weights are already in the Hugging Face cache (`need_weights` in `tests/conftest.py`), so no test run downloads one |
| S4 | as S1 | as S1 | `toki instructions` prints `src/toki/instructions.md` (package data): the section a repository appends to its `CLAUDE.md` or `AGENTS.md` so that its coding sessions run `toki review`. The backlog entry that planned a Yotamake plugin step was deleted; what a reader of the findings JSON must accept moved, with its anchor, to the pipeline reference's findings schema. The definition of done's plugin item reworded as toki's own hook. Guide section "Add the check to a repository" |
| S5 | as S1 | as S1 | The spec renamed `toki-diff-driven-similar-function-detection.md` and reworded so that it names no harness: a *caller* (a harness or one coding session) owns the review stage, the time budget, the loop and the round limit. 22 links in 18 files retargeted. ADR-0018 amended so that a later rename may retarget a link in an ADR. Product statements: the package description and docstring, the README, CLAUDE.md |
| S6 | as S1 | as S1 | The [install guide](../../guides/installing-toki.md) (install, `PATH`, first check, upgrade, uninstall, what a machine needs, where the judge may run). Version `0.1.0` in `pyproject.toml` and `uv.lock`; `toki --version` prints it |
| Close-out | as S1 | as S1 | This record; the backlog entries below; old names fixed in the backlog (`toki review` for the script, `src/toki/configs/` for `config/`) and in three experiment runners' comments |

Tests: `tests/test_review.py` and `tests/test_review_tally.py`, re-pointed at the command
with no assertion weakened, and extended for the two reports; `tests/test_cli.py` (a config
by name, by path and unknown; the default; `toki instructions` and the words its text must
not hold); `tests/test_embed.py` (the incomplete-install message); `tests/test_wheel.py`
(the built wheel installed into a fresh environment outside the checkout, with `--no-deps`
and this environment's packages borrowed, so nothing is downloaded: `toki review --help`,
`toki instructions`, and a tally that finds the shipped `v2`). `scripts/check` passed lint,
format, type-check, boundaries, docs and tests after each session from S2 on.

Checked by hand:

- The built wheel holds the three configs; installed outside the checkout,
  `toki index --config v9` exits 2 and names `v0`, `v1`, `v2`.
- The wheel's metadata lists torch and transformers under `Requires-Dist` and has no
  `Provides-Extra`.
- The tally in the trial repository printed the same text from the old script, the shim
  and `toki review --tally`: 3 runs in 2 sessions, no finding shown, under `v2`. Only the
  tally ran there; no check did.
- Sizes on this machine: `.venv` grew from 281 MB to 5.6 GB (the CUDA libraries 3.0 GB,
  torch 1.2 GB); the weights `v2` uses are 1.2 GB in the Hugging Face cache.

Not run: `uv tool install` itself, so the install guide's install, `PATH`, upgrade and
uninstall commands are untested; and no check with an installed tool on a real repository.
Both wait for the merge (What is left).

## Decisions taken along the way

- **The review's I/O goes in an adapter module, not in `review.py` (assumed, the
  recommendation).** "No file I/O outside `adapters/`" stays true without an exception, at
  the cost of a split in the move. Rejected: moving the script whole and recording an
  exception. ADR-0019.
- **The clearance reads "any repository a Claude coding agent works on" (assumed, the
  recommendation).** It keeps the reason ADR-0007 gave and names no harness. A run by hand
  on any other repository is not cleared; the instruction text and both guides say so.
  Rejected: "any repository the account's holder chooses", which is wider. ADR-0020.
- **Without `--config`, the commands run under `v2` (assumed).** A user of the installed
  tool who forgets the flag should not get the prototype. Rejected: leaving `v0`, or making
  the flag required.
- **torch and transformers are core dependencies (the user's).** One plain install command
  gives a tool that can embed. The cost is about 3 GB downloaded and 5.5 GB on disk for
  every install and CI run. The session before the answer had built the other option, an
  optional extra `toki[models]`, on the recommendation; S2b undid it.
- **The `models` tests are gated on cached weights (taken in S2b, for the user to
  review).** With torch always installed, the old gate (is torch importable) would have run
  them in CI and downloaded about 2 GB of weights. The new gate keeps CI as it was.
- **The instruction text starts from the trial's tested instruction (assumed).** Every
  path, the harness's own review step and its terms were removed; `--main`, `not checked`
  and the clearance paragraph were added. The reworded text has not been tried on a
  session.
- **The spec's file name is lower-case, and the dated outside review keeps its name
  (assumed).** History keeps its names; only links a rename would break were fixed.
- **Version `0.1.0` (assumed).** The tag `v0.1.0` is the user's, after the merge.
- **The plugin plan was dropped (the user's).** toki ships a command and an instruction
  text, and no Claude Code plugin of its own.

## Changes from the plan

- **A repository with no `src/` is still checked.** The plan took it as "cannot work as
  configured". Under the diff check `source_roots` only names the fallback modules, and
  scopes the sweep alone, so the report is a warning on a run that still checks, and it
  says what degrades. The warning matches a root at any depth, so a monorepo with
  `packages/*/src` gets none.
- **The models extra was built, then removed** (above). The plan's criterion for it was
  reworded to match the user's answer.
- **S3 was split.** The move was over the session size, as the plan had expected; the two
  reports became S3b.
- **The trial repository was not switched.** The plan put the switch after everything it
  needs is merged, and under autopilot nothing merges before the end. Installing the tool,
  switching the trial repository, the first run there and the tag wait for the merge. Two
  acceptance criteria are therefore not met yet: a run of the installed tool on a real
  repository, and the trial repository calling `toki review`. The shim was not kept
  (Review, below), so the trial repository gets an error until it is switched.
- **No experiment log linked a config file.** Two records did; each got a link-target-only
  fix, as did the two records that linked the deleted backlog entry or its anchor.
- **ADR-0018 gained an amendment.** Its decision 6 did not cover a link in an ADR broken by
  a later rename; the spec's rename needed it in seven ADRs.

## Review

Pull request #48 was reviewed by the user, with Claude Code. The decisions above were
confirmed. Fixed before the merge:

- **The shim and the old config paths both go (the user's).** `scripts/review.py` is
  deleted, and `--config <toki>/config/vN.toml` gets no fallback; the
  [upgrade guide](../../guides/upgrading-toki.md#across-the-move-to-an-installed-tool) gives
  `--config vN`, re-indexing under `v2`, and the switch to `toki review`.
- **`toki review` defaults to the name `v2`**, not the installed file's path, so `run.json`
  records the same value on every machine.
- **`run.json` records the toki that ran** (`toki`: the package version, and the commit of a
  git install), since the version stays `0.1.0` between releases.
- **No command needs a home directory to start.** The default `--home` was computed at
  import, so `toki --version` died where `HOME` cannot be resolved; it is now read when a
  review runs.
- Smaller ones: `--tally` on an unreadable config says why; the instruction text starts
  with a blank line, so `toki instructions >> CLAUDE.md` gives a heading after a file with
  no final newline; a set frozen since the config move names `src/toki/configs/v1.toml`,
  now changeable; the `models` gate also needs the weights in the cache; ADR-0014 and
  ADR-0015 carry a note on ADR-0020's wording; and ADR-0019's amendment records
  `review.py`'s own config read.

Left in the backlog: the source-root warning's predicate, the instruction text's version,
and a CPU-only torch, raised to high priority.

## What is left

- The first run of the installed `toki review` on real work in the trial repository
  (the other steps after the merge are done; Status, above) —
  [backlog entry](../../backlog.md#run-the-installed-toki-check-end-to-end-in-the-trial-repository)
- The `models` tests in CI, and a CPU-only torch —
  [backlog entry](../../backlog.md#ci-skips-the-tests-that-load-a-real-model-and-every-install-carries-cuda)
- A rule for when the version changes —
  [backlog entry](../../backlog.md#no-rule-says-when-the-version-changes)
- Two of the spec's open questions that now have answers —
  [backlog entry](../../backlog.md#two-of-the-specs-open-questions-now-have-answers)
- The run folders' file mode, the I/O contract and `review.py`, the source-root warning's
  count, a main branch with no shared history —
  [backlog entry](../../backlog.md#toki-check-small-gaps-left-from-the-reviews-move-into-the-package)
- The instruction text and the review's words kept in step by hand —
  [backlog entry](../../backlog.md#the-instruction-text-is-kept-in-step-with-toki-check-by-hand)
- The experiment runners' `--config` —
  [backlog entry](../../backlog.md#experiment-runners---config-takes-a-path-only-and-defaults-to-v0)
