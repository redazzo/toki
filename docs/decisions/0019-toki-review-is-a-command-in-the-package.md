---
kind: decision
date: 2026-12-05
status: superseded
---

# ADR-0019: `toki review` is a command in the package, with its I/O in an adapter module

- **Status:** Superseded by [ADR-0021](./0021-command-line-for-everyday-use.md) (2026-12-06).
  Accepted 2026-12-05, on the user's approval of the stand-alone effort's plan and its
  design; written under autopilot before any code moved, with the choice in decision 2 taken
  as recommended, which the user confirmed at the review of pull request #48.
- **Date:** 2026-12-05
- **Work record:** [toki made a tool of its own](../records/2026/2026-12-05-toki-stand-alone.md)
- **Supersedes:** [ADR-0011](./0011-review-script-outside-the-package.md): its decisions 1
  and 2 (a script outside the package that does its own I/O and imports only `toki.cli`) are
  replaced; its decision 3 (N5) is restated here as decision 4.
- **Amends:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the invariant
  "only `pipeline.py` and `cli.py` import adapters" gains `review.py` (decision 3).
  [ADR-0002](./0002-experiments-as-a-second-composition-root.md): its 2026-11-26 amendment
  (`scripts/review.py` may also do its own I/O outside the package) ends when the script is
  removed; `experiments/` is then again the only code outside the package that does its own
  I/O.
- **Builds on:** [ADR-0010](./0010-judge-filters-invoking-llm-decides.md): the report the
  invoking LLM reads is unchanged.
  [ADR-0013](./0013-index-if-missing-reuses-a-published-build.md): the review still indexes
  its base with `--if-missing`.
  [ADR-0018](./0018-rename-yotadiff-to-toki.md), decision 5: toki stays private and
  installed from source; an install from its git repository is one.

## Context

ADR-0011 kept the one-command check of uncommitted work as a script, `scripts/review.py`,
outside the package: it does its own git, file and lock I/O and calls `toki.cli`. It chose
that "to achieve first use without changing the package", and rejected a `toki review`
command because "whether the command stays at all is decided after first use".

First use has run (the
[first-use record](../records/2026/2026-11-25-first-use-with-yotamake.md)), and the command
stays: it is how a coding session runs the check. The user now wants toki to be a tool of
its own, installed from its git repository and run in any repository with one command. A
script under `scripts/` is not in the wheel: the build packages `src/toki` only, and the one
entry point is `toki = "toki.cli:main"`. Today the script runs only from a checkout, by the
path of that checkout's interpreter and of the script.

So the review has to move into the package. Inside the package, ADR-0001's rules apply to
it: no I/O outside `adapters/`, and only the composition root and the entry point import
adapters. The script, at 566 lines, mixes two things: the order of steps with what it prints
and tallies, and the I/O (git calls, a snapshot commit made with a temporary index, a lock
file, the run folder's files).

**This ADR states the decided design; the code has not moved at its date.** Until the change
that moves it, `scripts/review.py` runs as before and keeps to ADR-0011's three rules, and
CLAUDE.md, the import-linter contracts and the reference docs describe the script as it is.
That change updates them in the same branch.

## Decision

In the context of checking uncommitted work from an installed toki, facing a script that no
wheel holds and the package's rule that I/O lives in adapters, we decided for **a `toki
review` command whose orchestration is a module of the package and whose I/O is an adapter
module** (and against moving the script whole with an exception to the I/O rule, new ports,
or a second entry point that stays outside the package) to achieve one installed command
that keeps the rule guarding N5 without an exception, accepting a larger move than copying
the file and one more module that may import adapters.

1. **`toki review` is a subcommand of the `toki` command**, beside `index`, `check` and
   `sweep`, with the script's arguments (`--tally` among them). It is not a pipeline stage.
   What it does, prints, saves and returns starts as what `scripts/review.py` does: the move
   itself changes no behaviour. What the command gains afterwards (a shipped config's name
   for `--config`, its one-line reports) is not decided here.
2. **The orchestration is `src/toki/review.py`; the I/O is
   `src/toki/adapters/review_home.py`.** `review.py` holds the order of steps, the text it
   prints and the tally's arithmetic. `adapters/review_home.py` holds every git call, the
   snapshot commit, the lock, and the reads and writes of the run folder and the home
   directory. It has no port, like `adapters/files.py`: there is one implementation and
   nothing swaps it. "No network, model, database or file I/O outside `adapters/`" holds for
   the review as for the rest of the package.
3. **`review.py` may import `adapters/`; it builds no implementation of a port.** The rule
   becomes: only `pipeline.py`, `cli.py` and `review.py` import `adapters/`. The
   import-linter layers become `cli > pipeline | review > adapters | stages > ports > model`.
   `review.py` runs `index` and `check` through a callable that `cli.py` hands it, so it
   does not import `cli.py` and never constructs an embedder, an index, a judge or a store.
   The composition roots stay `pipeline.py` (with `cli.py`) and `experiments/`.
4. **N5 still holds.** Neither `review.py` nor `adapters/review_home.py` opens a network
   connection or calls a model. Code leaves the machine only through the adapters that
   `index` and `check` already use, under the clearances those have.
5. **`scripts/review.py` goes.** It may stay for a time as a shim that only calls the
   command, so that a repository whose instructions name the script keeps working until they
   are changed. The shim does no I/O of its own and is then deleted.

### Alternatives considered

- **Move the script whole into `toki/review.py` and record an exception to "no I/O outside
  `adapters/`".** Less work, but the rule is what keeps every route out of the machine in
  one directory (N5), and an exception for 566 lines of git and file calls weakens it for
  every later reader.
- **Ports for the review's git, lock and run files.** ADR-0011 rejected this and the reason
  stands: each port would have one implementation and one caller.
- **Keep the script outside the package and ship it as a second entry point.** An entry
  point has to name a module in the wheel, so the script would be in the package under
  another name, with ADR-0011's unchecked I/O.
- **Keep ADR-0011 and install from a checkout only.** It is what the user asked to end.

## Consequences

- **Positive:** an installed toki runs the review with one command, from any directory; the
  review's imports are checked by import-linter instead of by review alone; the script's
  JSON writer can fold into `adapters/files.py`, ending the overlap ADR-0011 accepted; the
  exception for code outside the package shrinks back to `experiments/`.
- **Negative / accepted trade-offs:** the move re-points about 750 lines of tests; a third
  module may import adapters, so "who builds adapters" and "who imports adapters" are no
  longer the same list; `adapters/review_home.py` is a seventh adapter module with no port;
  between this ADR and the move, the ADR in force describes code that does not exist yet.
- **Invariants this protects:** no I/O outside `adapters/` in the package, the review
  included; only `pipeline.py`, `cli.py` and `review.py` import `adapters/`; only
  `pipeline.py`, `cli.py` and `experiments/` build implementations of ports; the review
  makes no network or model call of its own; nothing in `toki` imports `scripts` or
  `experiments`.

## Amendment, 2026-12-05

`review.py` reads the config's version and `source_roots` through `adapters/files.py`
itself, beside the `Config` that `index` and `check` build through `cli.py`: it must fail
open on a bad config, where `cli.py` exits 2. That is an exception to the pattern "one
`Config` object built by `cli.py` and passed in", recorded in CLAUDE.md's Patterns. The
shim of decision 5 was not kept: `scripts/review.py` was deleted before the merge, with no
fallback for the old `config/vN.toml` paths.

## References

- [ADR-0011](./0011-review-script-outside-the-package.md): the decision this supersedes.
- `scripts/review.py`: the code that moves. `pyproject.toml`: the entry point and the
  import-linter contracts.
- [Architecture reference](../reference/architecture.md#layer-rules-and-the-io-boundary-check):
  the layer rules as the code has them today.
- [Checking a diff](../guides/checking-a-diff.md#check-uncommitted-work-in-one-command): what
  the review does.
