---
kind: decision
date: 2026-12-05
status: superseded
---

# ADR-0018: The project is renamed from yotadiff to toki, with no fallback for the old names

- **Status:** Superseded by [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) (2026-12-20). Accepted (2026-12-05). Written under autopilot in session S1 of the rename
  effort, before any code was renamed; accepted by the user at the effort's review.
- **Date:** 2026-12-05
- **Amends:** [ADR-0012](./0012-module-map-from-repository-declarations.md), decision 3: the
  override file is `.toki/modules.toml`.
  [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md), decision 5: the
  deliberate-copies file is `.toki/sweep.toml`.
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), decision 4: a
  repository's data directory is `~/.local/share/toki/<repo>-<hash>/`.
- **Builds on:** [ADR-0011](./0011-review-script-outside-the-package.md): `scripts/review.py`
  still calls only the CLI, now `toki.cli`.

## Context

The project, its package, its command and the files it reads in a target repository are all
named yotadiff. The user chose a new name, toki. At the survey (`00f2615`) the old name was
on 909 lines in 202 tracked files: 728 lines in 161 live files (code, tests, configs, guides,
reference) and 180 in 40 history files (ADRs, records, experiment logs). Outside the
repository it names the GitHub repository, the local data directory
(`~/.local/share/yotadiff`, one repository's data), the project folder and one other
repository's instructions.

Three of the names are fixed by ADRs or read by other people's code, so changing them is a
decision, not an edit: the two files a target repository may hold, `.yotadiff/modules.toml`
(ADR-0012) and `.yotadiff/sweep.toml` (ADR-0015), and the data directory (ADR-0014). No
repository under the user's projects has a `.yotadiff/` folder yet, and the data directory is
keyed by a hash of the repository path, not by the tool's name, so a plain move keeps it.

`toki` is taken on PyPI by an unrelated project. yotadiff is private and installed from
source with uv, so the clash blocks only publishing under that name.

## Decision

In the context of the whole project, facing a new name chosen by the user, we decided for
**renaming every live use of the name at once, with no fallback for the old names** (and
against keeping the old names beside the new ones, or picking a name free on PyPI) to leave
one name in code, files and docs, accepting that anything still using an old name stops
working without a warning.

1. **The name and its spellings.** `yotadiff` becomes `toki`, `Yotadiff` becomes `Toki` and
   `YOTADIFF` becomes `TOKI`: the distribution and the package (`src/toki/`), the command
   (`toki index`, `toki check`, `toki sweep`), the error base class (`TokiError`), and the
   message prefixes and temporary-directory prefixes that carry the name.
2. **Target-repository files.** A target repository declares its module map in
   `.toki/modules.toml` and its deliberate copies in `.toki/sweep.toml`. Their format, and
   how they are read, are unchanged.
3. **Environment and data.** Tests that call a paid API run only when `TOKI_LIVE=1`. A
   repository's data directory is `~/.local/share/toki/<repo>-<hash>/`; the existing one is
   moved there.
4. **No fallback.** The old names are not read: no `.yotadiff/` lookup, no `YOTADIFF_LIVE`,
   no `~/.local/share/yotadiff`, no `yotadiff` command or import alias. Nothing outside this
   repository relies on them yet, and a fallback would keep the old name in the code for good.
5. **The PyPI clash is accepted.** The project is not published, so the name stays. If it is
   ever published, the distribution needs another name; the import name and command can stay
   `toki`.
6. **Older ADRs get the new name, once.** As a one-off exception to "never edited", the
   rename replaces the name in the earlier ADRs and their index, `.yotadiff/` paths included,
   so the decisions in force read as the code does. Their decisions are not changed. Records
   and experiment logs keep "yotadiff" as written: where they say yotadiff, they mean toki.
   Only links in them that a renamed file would break are fixed. Live text that a recorded
   hash pins keeps the old name too: the experiment runner's git identity, part of the base
   commits a dataset records, and the header comments of `config/v1.toml` and
   `experiments/configs/v1-sweep-hono.toml`, whose SHA-256 the experiment logs give.

### Alternatives considered

- **Read the old names as a fallback.** It would spare nothing today, since no repository
  holds a `.yotadiff/` folder and the one data directory is moved by hand, and it would leave
  two names in the code and docs.
- **Pick a name free on PyPI.** The project is private and installed from source; the user
  chose toki.
- **Leave older ADRs as written.** Every ADR in force would then name files and a command
  that no longer exist, and a reader would have to translate each one.

## Consequences

- **Positive:** one name in the code, the command, the target-repository files and the live
  docs; the ADRs in force match the code.
- **Negative / accepted trade-offs:** a `.yotadiff/` folder, a `YOTADIFF_LIVE` setting or a
  script calling `yotadiff` stops working silently; the name cannot be published to PyPI as
  is; records and experiment logs use a name the code no longer has; the older ADRs were
  edited once, against the rule.
- **Invariants this protects:** the package, the command and every path or variable it reads
  carry the name toki only; `.toki/modules.toml` and `.toki/sweep.toml` are the only
  target-repository files it reads; the import-linter contracts in `pyproject.toml` name the
  `toki` package.

## References

- `src/toki/adapters/module_map.py` (`OVERRIDE_PATH`), `src/toki/adapters/sweep_file.py`
  (`SWEEP_FILE_PATH`), `scripts/review.py` (`DEFAULT_HOME`), `pyproject.toml` (name, script,
  import-linter contracts, `live` marker).

## Amendment, 2026-12-05

Decision 6 fixed, in records and experiment logs, only the links a renamed file would break.
It did not say what happens to a link in an ADR when a file is renamed later. This adds
that detail; no numbered decision changes.

- **A link to a renamed file is pointed at the new name, in an ADR as in a record or an
  experiment log.** Only the link's target changes. The link's text and the prose around it
  stay as written, so this is not an edit of what the ADR says and does not count as an
  amendment of the ADR it touches.
- **First use.** The spec, `docs/specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md`,
  became [toki-diff-driven-similar-function-detection.md](../specifications/toki-diff-driven-similar-function-detection.md)
  when toki became a tool of its own. The links to it in ADRs 0001, 0005, 0008, 0009, 0012,
  0015 and 0017, and in four records, were pointed at the new name.
