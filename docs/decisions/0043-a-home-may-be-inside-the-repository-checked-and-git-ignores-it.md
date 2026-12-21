---
kind: decision
date: 2026-12-22
status: current
---

# ADR-0043: toki's home may be inside the repository it checks, and each repository's folder under it tells git to ignore it

- **Status:** Accepted (2026-12-22), on the user's answer to the least-surprise effort's D9
  at the review of pull request #102 (2026-12-21: allow it) and on their choice, the next
  day, of a folder that git ignores over a warning, and of a new ADR over an amendment.
- **Date:** 2026-12-22
- **Supersedes:**
  [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
  decision 2 (one home, outside the repository checked) and the part of its invariants on
  where the home may be: restated whole here as decision 1, with the refusal of a home
  inside the repository checked removed. The decision map below says where each went.
- **Builds on:**
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), decision 8
  (toki's working tree holds no data from a non-public repository), and
  [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
  decision 5 (a refused home is a bad command line, exit 2, `check` included).

## Context

ADR-0039, decision 2, refused a home inside the repository checked: runs and index builds
quote the code they checked, and a folder of them inside the repository could be committed,
or be swept into the snapshot commit `toki check` makes of uncommitted work with `git add
-A`. The least-surprise effort raised the refusal as D9, since it limits what a person may
do with their own code and their own repository; it was not answered in the effort's
sessions. At the pull request's review the user chose to allow it.

Two ways to keep the code out of git were weighed: leave the home out of the snapshot and
warn while git does not ignore it, or make git ignore it. The first was built and reviewed:
a pathspec in the snapshot, a `git check-ignore` call per command, and a warning wired into
four commands, which still let a person who missed the warning commit the folder. The second
is the convention `.venv`, `.pytest_cache` and `.ruff_cache` follow: a `.gitignore` holding
`*` inside the folder ignores the folder whole, for toki's snapshot and for any `git add`,
with nothing to warn of.

## Decision

1. **One home, which may be inside the repository checked.** Every command that reads or
   writes a repository's data uses one directory, `<home>/<repo-key>/`, which holds the
   store and the index builds (`data/`), the saved runs (`runs/`) and the locks. The home is
   `--home`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`. The
   repo key is the repository's name and a hash of its common git directory, the same from
   every worktree. A home inside toki's own checkout is refused as a bad command line (exit
   2, `check` included), since runs quote the code checked and ADR-0034, decision 8, keeps
   that out of toki's working tree. A home anywhere else is allowed: inside the repository
   checked, or inside some other git working tree, as some people keep their home directory.
   No command takes a data directory or the repository as an argument; a harness that wants
   its own location passes `--home`.
2. **Each repository's folder under the home tells git to ignore it.** When a command makes
   or opens `<home>/<repo-key>/`, it writes a `.gitignore` there holding `*` if none is
   there, and leaves one that is there as it is. Git then ignores the folder whole, wherever
   the home is: toki's snapshot of uncommitted work, which leaves ignored files out, never
   holds it, and nor does a person's `git add`. It goes in the repository's folder, not the
   home's top, since a home may be the repository's own top, which a `*` there would ignore
   whole.
3. **Nothing is said of it.** A home inside the repository is a choice its owner made, and
   git ignoring it keeps it out of commits and snapshots, so no command warns of it. What
   git's rules do not reach is a trade-off below.

## Consequences

- **Positive:** a person may keep toki's indexes and runs beside their code, under a name
  they choose, and nothing toki writes there reaches a commit or a snapshot. The rule needs
  one file and no git call. A home outside every repository gets the same file, which does
  no harm, and protects a home kept in a working tree of dotfiles.
- **Negative / accepted trade-offs:** the folder is ignored by git's rules alone, so `git
  add -f` still adds it, as it would any ignored file. An edited `.gitignore` is kept as it
  is, so a person who edits it answers for what git then adds; a deleted one comes back at
  the next command. `git clean -x` (or `-X`) deletes it with the other ignored files: the
  indexes, the saved runs and the answers recorded in them. A tool that copies the tree
  without reading `.gitignore` (a Docker build context, `rsync`, a zip of the folder) takes
  the saved runs with it, and they quote the code checked and uncommitted work. A home at
  the repository's top puts each
  repository's folder beside the code, where a listing shows it. The file is written into
  the repository's tree when the home is inside it; ADR-0042's list of the files toki writes
  in a repository is about the repository's own files, and the home is a place the person
  named, not one of them.
- **Invariants this protects:** every command keeps its data under one home, never inside
  toki's working tree, and git ignores each repository's folder under it.

## Decision map

| Superseded | Where it went |
|---|---|
| ADR-0039 d2 (one home: its parts, its order, the repo key, no data-directory argument) | d1 |
| ADR-0039 d2 (a home inside the repository checked is refused) | ended: allowed by d1, kept out of git by d2 |
| ADR-0039 d2 (a home inside toki's checkout is refused; one inside another working tree is not) | d1 |
| ADR-0039 invariant (data under one home, never inside the repository checked or toki's working tree) | this ADR's invariant |

- `src/toki/adapters/home.py` (`home_for`, `repo_home`, `SELF_IGNORE`).

## References

- [Least-surprise record](../records/2026/2026-12-20-toki-least-surprise/README.md), D9.
- [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
  decision 2 and its alternatives.
