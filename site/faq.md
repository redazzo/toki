# FAQ

## Which languages does it support?

TypeScript and Python: `.ts`, `.mts`, `.cts`, `.tsx`, `.py` and `.pyi` files, in a repository
of either language or of both. The default configuration, `v6`, serves both: it leaves out
each language's tests, stubs, generated code, migrations and build output. Each parser sits
behind a port, so further languages can be added as adapters, each with its own noise filter
and a fresh check of the cuts.

## Should I run a check or a sweep?

Both, for different purposes. A coding session runs `toki check` on every branch, to catch a
copy while undoing it takes one edit. You run `toki sweep` from time to time, to list the
copies already in the codebase. See [Sweeping a repository](sweep.md).

## Why did it not find a duplicate that I can see?

Usually for one of four reasons:

- **The code is too small.** Functions under five statements and blocks under three are not
  embedded, and a proof needs a run of four statements, so a one-line rule repeated across
  short functions goes unseen.
- **The code is excluded.** Tests, type declarations, generated and vendored files are left
  out, as is code outside the source folders in a sweep.
- **The re-write is too different.** A pair is shown only when its cosine reaches the cut
  (0.70 in `v6`) or a proof finds it, so a re-write that the model finds less alike is missed.
- **The copy lies outside the change.** A check searches only the units that a diff touches,
  so a copied block inside a changed function is not searched when the change lies outside
  that block.

Leave the small cases to review.

## Why does it report only my code?

A check compares only the functions and blocks that your change touches, so duplication that
was already present elsewhere is not attributed to a new edit. To see the duplication already
in a repository, run [`toki sweep`](sweep.md).

## Why is a finding I decided to keep shown again?

Nothing yet writes toki's suppression list, so a pair that was decided `keep` is shown again
on every check that touches it. Its id stays the same while neither side's code changes, so an
agent can recognise it.

## Most of the findings are not copies. Is something wrong?

No. The cut is set low, at 0.70, because any higher cut lost real copies, and as a result about
four in five cosine findings are not copies. A cosine says only that two pieces look alike;
the agent reads each pair and keeps both by default. A `proof` finding, by contrast, is
certain to be a copy.

## How long does a check take?

The first check in a repository builds an index of the main branch, which takes from under a
minute to a few minutes, longer on a CPU. After that, a check took 5 to 11 seconds in use. A
coding session should still run it in the background.

## What does it cost?

The check itself costs only your machine's time: the embedding model runs locally, and toki
calls no paid service under the shipped configurations. The coding agent's reading of the
findings is the real cost: in one trial, sessions with toki cost 61% more and took 2.5 times as
long. See [Evidence and limits](evidence.md).

## Does it need a GPU?

No. It uses a GPU when torch detects CUDA, and the CPU otherwise. An index built on a GPU is
not reused on a CPU; each kind of machine builds its own.

## Does it work on Windows?

No. toki locks its files with `flock`, so it needs Linux or another POSIX system.

## Will it change my code?

No. `toki check` and `toki sweep` only report. The only command that writes into a repository
is `toki setup`, and it asks first. A coding agent that follows the section `toki setup` adds
changes nothing without your approval.

## What happens when it fails?

A check prints `toki check: failed while …`, then the reason and its fix, and exits 0, so the
coding session carries on unchecked. `toki status` reveals most problems before a check meets
them.

| Message starts with | Fix |
|---|---|
| `toki: command not found` | Run `uv tool update-shell` and open a new shell. |
| `… is not in a git working tree` | `cd` into a repository, or pass `-C PATH`. |
| `no main branch found` | Pass `--main BRANCH`, or set `main` under `[repository]` in `.toki/config.toml`. |
| `the check used up its … s of time` | Check a smaller diff, or raise `time_budget_s`. |
| `The index it uses may be missing or damaged` | Run the `toki index … --rebuild` command that it gives. |

## Why is it called toki?

A toki is a Māori adze: a stone blade, often of pounamu (greenstone), lashed to a wooden
handle. It shaped wood: it hollowed out a waka (canoe), dressed a beam for a house or roughed
out a carving, removing what was not needed so that the form underneath could show. toki does
the same job for a codebase. It points at the extra copy, so that one piece of code can do
what two were doing.
