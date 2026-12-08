# FAQ

## Which languages does it support?

TypeScript and Python: `.ts`, `.mts`, `.cts`, `.tsx`, `.py` and `.pyi` files, in one repository
or both in the same one. Set a Python repository up with `toki setup --config v4`: the
default config was made for TypeScript, and `v4` adds Python's exclusions, a judge prompt
that names no language, and an instruction for the embedding model. Each parser sits behind a port, so other languages can be
added as adapters.

## Why didn't it find a duplicate I can see?

Most often the code is too small. Functions under five statements and blocks under three
are not indexed, so a statement repeated across several short functions goes unseen. Tests,
type declarations and generated or vendored files are left out too. And toki favours
precision: the judge is told to answer `not_similar` or `intentional` whenever it is in
doubt, and `not_similar` is not shown. Leave the small cases to review.

## Why does it report only my lines?

A change is held responsible only for the lines it touches. Duplication that was already
there is not blamed on a new edit. To see the duplication already in a repository, run
[`toki sweep`](commands.md#toki-sweep).

## How long does a check take?

The first check in a repository builds an index of the main branch, which takes a few
minutes (longer on a CPU). After that, a check takes from seconds to several minutes,
almost all of it in judge calls, one per candidate pair. Verdicts are cached, so checking
the same code again is quick.

## What does it cost?

With the default `cli` judge, the calls run on your Claude subscription and count toward
its usage limits. With the `api` judge, each call is billed to your Anthropic API key.
Embedding runs locally and costs nothing.

## Does it need a GPU?

No. It uses a GPU when torch sees CUDA, and the CPU otherwise. An index built on a GPU is
not reused on a CPU; each kind of machine builds its own.

## Does it work on Windows?

No. toki locks its files with `flock`, so it needs Linux or another POSIX system.

## Will it change my code?

No. `toki check` and `toki sweep` only report. The only command that writes into a
repository is `toki setup`, and it asks first. A coding agent that follows the section
`toki setup` adds changes nothing without your yes.

## What happens when it fails?

It prints `toki check: failed while …`, then the reason and its fix, and exits 0. A coding
session carries on unchecked. `toki status` shows most problems before a check meets them.

| Message starts with | Fix |
|---|---|
| `toki: command not found` | Run `uv tool update-shell` and open a new shell. |
| `… is not in a git working tree` | `cd` into a repository, or pass `-C PATH`. |
| `the claude command is not on the PATH` | Install Claude Code and run `claude` once to sign in, or switch to the `api` judge. |
| `no main branch found` | Pass `--main BRANCH`, or set `main` under `[repository]` in `.toki/config.toml`. |
| `the check used up its … s of time` | Check a smaller diff, or raise `time_budget_s`. |
| `The index it uses may be missing or damaged` | Run the `toki index … --rebuild` command it gives. |

## Why is it called toki?

A toki is a Māori adze: a stone blade, often pounamu (greenstone), lashed to a wooden
handle. It shaped wood: it hollowed out a waka (canoe), dressed a beam for a house or
roughed out a carving, taking off what isn't needed so the form underneath can show. toki
does the same job for a codebase. It points at the extra copy, so one piece of code can do
what two were doing.
