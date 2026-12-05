# Spec — toki CLI redesign

Agreed 2026-12-06 (pending approval at the end of S0). What must be true when this work is
done. No backward compatibility (user, 2026-12-06).

## Problem

Someone new to toki has to learn its storage layout, its build keys and its internal terms
before a command works, and gets JSON and jargon back. The commands should work from inside a
repository with no options, and every message should say what happened and what to run next.

## Scope

- Everyday commands: `toki check` (uncommitted work vs the main branch; `--commits A..B` for
  two commits), `toki sweep`, `toki status`, `toki setup`, `toki history`, `toki answer`.
  Low-level: `toki index` and `toki instructions`. `toki review` and `--tally` are removed.
- One storage home per repository for every command; indexes built on demand, under a lock.
- Run from inside the repository (`-C PATH` for elsewhere); main branch detected.
- Repository config discovered at `.toki/config.toml`, building on a shipped config.
- Readable output by default, `--json` for machines; progress during long steps.
- Messages rewritten; consistent exit codes.
- Store refuses an old schema instead of upgrading it.
- Docs, `instructions.md` and tests follow.

## Not in scope

- Changes to what toki detects or how it judges (stages, prompts, thresholds).
- Publishing to PyPI (backlog: the name is taken).
- Migrating existing data directories or run folders.

## Acceptance criteria

- **A1** — In a repository with uncommitted work and no prior toki run, `toki check` with no
  options builds the base index, checks the work and prints readable findings. _Check:_ test
  over a fixture repository with a fake embedder and judge; one manual run on a real repo
  (model download cannot be seen by a test).
- **A2** — `toki sweep` with no options sweeps HEAD, reusing the index `toki check` built when
  the commit and config match, and building one otherwise. _Check:_ test.
- **A3** — Every command that reads or writes a repository's data uses the same home
  (`$XDG_DATA_HOME/toki/<repo-key>/`, else `~/.local/share/toki/<repo-key>/`; `--home`
  overrides). No everyday command takes `--data` or a positional repository. _Check:_ test;
  `toki <cmd> --help` for each.
- **A4** — Two commands that need the same missing build at once build it once; a running
  check's build is never pruned under it. _Check:_ test with two processes or threads.
- **A5** — The main branch is taken from `origin/HEAD`, else a local `main` or `master`, and
  `--main` overrides. When none is found the message names `--main`. _Check:_ test.
- **A6** — A `.toki/config.toml` with `extends = "<shipped config>"` is found and applied
  without `--config`; a bad one names the file, the key and what is accepted. _Check:_ test.
- **A7** — Each everyday command prints text by default and one JSON document with `--json`;
  `index` too. _Check:_ test per command.
- **A8** — Steps that can take more than a few seconds (model load, parsing, embedding,
  judging) print progress on stderr when it is a terminal, and nothing extra with `--json`
  or when stderr is not a terminal. _Check:_ test with a fake terminal; one manual run.
- **A9** — Every message a user can see names no stage, F/N/D/ADR number, Python class or
  config key without saying what it means, and each failure ends with the next step (a
  command or file to change). _Check:_ a test listing the messages; review of the list.
- **A10** — Exit codes follow the ADR from S1, the same for every command, and `--help`
  lists them. _Check:_ test.
- **A11** — `toki answer <finding> …` records a person's or agent's answer to a finding of the
  latest run (or a named run), and `toki history` counts them. _Check:_ test.
- **A12** — `toki status` reports the repository, main branch, config and its source, home and
  its builds, judge readiness, model weights present, and whether `source_roots` matches the
  code, each problem with its fix. _Check:_ test with fakes.
- **A13** — `toki setup` detects the main branch and source folders, writes
  `.toki/config.toml` and offers to add the instructions to `CLAUDE.md` or `AGENTS.md`,
  writing each file only after a yes (or `--yes`). _Check:_ test.
- **A14** — Opening a store of another schema version is refused with a message that names
  the path, what deleting it loses, and the command to run. _Check:_ test.
- **A15** — `toki` with no command prints a short start guide and exits 0; `--help` of each
  command has no ADR numbers and ends with examples. _Check:_ test.
- **A16** — The guides, reference docs, root `README.md`, `CLAUDE.md` and `instructions.md`
  describe only the new commands; `grep` for `toki review`, `--tally`, `--data` (outside
  `toki index` and experiments) finds nothing in them. _Check:_ grep in close-out.
