---
kind: decision
date: 2026-12-06
status: superseded
---

# ADR-0023: `toki setup --main` saves the main branch in the repository's config, outside `Config`

- **Status:** Superseded by [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) (2026-12-20). Accepted (2026-12-06), on the user's choice in the review of the CLI redesign
  (pull request #51)
- **Date:** 2026-12-06
- **Amends:** [ADR-0021](./0021-command-line-for-everyday-use.md): decision 4 (how the main
  branch is found) gains a step between `--main` and detection, and decision 9 (what
  `toki setup` writes) gains the main branch, when `--main` names it.
- **Builds on:** [ADR-0021](./0021-command-line-for-everyday-use.md), decision 8: `cli.py`
  still builds the one `Config` (N4), and reads the saved branch beside it.

## Context

ADR-0021 decision 4 finds the main branch from `origin/HEAD`, else a local `main` or
`master`, with `--main` to override it; decision 9 says `setup` "detects the main branch".
Nothing saves a branch named with `--main`. The pull request's review found that in a
repository whose main branch is not found by itself, `toki setup --main work` reported
`main branch: work`, and a plain `toki status` straight after said `not found`: every later
command needs `--main`, and the pasted instructions leave a coding session to work that out,
so its `toki check` fails open and checks nothing.

## Decision

1. **A `[repository]` table in `.toki/config.toml`.** It says what toki needs to know of
   the repository rather than of the check. Its one key, `main`, names the main branch. It
   is no part of `Config`: it sets no override, changes no version, and no stored build,
   transform or cached verdict depends on it. A table with another key, or a value that is
   not a non-empty string, is a `ConfigError` naming it, like any bad key.
2. **The order (amends decision 4).** The main branch is `--main`'s, else the one the
   repository's own config saves, else the one `origin/HEAD` points at, else a local `main`
   or `master`. The saved branch is read from the repository's own file whatever config
   `--config` names: it belongs to the repository, not to a config. `cli.py` reads it and
   passes it in with the request, as it does `--main`, so `commands.py` reads no config.
3. **What `setup` writes (amends decision 9).** When `--main` names the branch, the
   `.toki/config.toml` that `setup` creates saves it. A branch found without `--main` is
   found again each time, so it is not saved. A `.toki/config.toml` already there is kept as
   it is, as before. `setup`'s closing checks look without `--main`, so they show what later
   commands meet.

### Alternatives considered

- **Say so and save nothing.** `setup` would report that every later command needs
  `--main`. It keeps ADR-0021 as written, but leaves a coding session to add the flag.
- **Put the branch in the instruction section's command** (`toki check --main work`).
  `toki status` and a person's `toki check` would still not find it.
- **A `Config` field.** The main branch would change the config's identity and its
  overrides, though nothing stored depends on it.

## Consequences

- A repository whose main branch is not found by itself is set up once, with
  `toki setup --main BRANCH`, and every command finds the branch after that.
- A repository config holds two kinds of key: the check's (`Config`) and the repository's
  (`[repository]`). The configuration reference describes both.
- A bad `[repository]` table makes the whole config bad, as any bad key does; reading the
  saved branch alone ignores the error, which the config's own check reports.

## References

- [ADR-0021](./0021-command-line-for-everyday-use.md): decisions 4, 8 and 9.
- [Configuration reference](../reference/configuration.md#the-repositorys-own-config): the
  `[repository]` table.
- `src/toki/adapters/files.py` (`repository_main`), `src/toki/cli.py` (`_main_of`),
  `src/toki/commands.py` (`setup_plan`): the code.
