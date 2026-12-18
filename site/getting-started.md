# Getting started

This page installs toki, sets up one repository, runs a first check, hands the check to the
repository's coding sessions and runs a first sweep. Apart from the downloads, it takes a few
minutes.

## What you need

- **Linux or another POSIX system.** Windows is not supported, because toki locks its files
  with `flock`.
- **[uv](https://docs.astral.sh/uv/)** (`uv --version`). toki needs Python 3.12 or later,
  which uv finds or downloads by itself.
- **git** (`git --version`). toki runs only inside a git repository.
- **Disk space and a network connection.** The install downloads about 3 GB and occupies about
  5.5 GB on Linux, because the embedding model runs on torch and transformers, and torch's
  Linux build bundles CUDA. The first check then downloads the model weights, about 1.2 GB,
  into `~/.cache/huggingface`.
- **A TypeScript or Python repository.** toki reads `.ts`, `.mts`, `.cts`, `.tsx`, `.py` and
  `.pyi` files.

A GPU is optional: the model uses one when torch detects CUDA, and the CPU otherwise, more
slowly. Under the shipped configurations, toki sends no code off your machine
([Where your code goes](privacy.md)).

## 1. Install

```bash
uv tool install git+https://github.com/redazzo/toki
```

The install ends with `Installed 1 executable: toki`. To stay on one release, name its tag:
`git+https://github.com/redazzo/toki@v0.6.1`.

If uv warns that its tool directory is not on your `PATH`, run `uv tool update-shell` and
open a new shell. `toki --version` should then print the version, such as `toki 0.6.1`.

## 2. Set up a repository

```bash
cd path/to/repo
toki setup
```

`toki setup` finds the main branch and the source folders, then offers to write two files,
showing each and asking before it writes:

- **`.toki/config.toml`**, the repository's own settings: the shipped configuration it builds
  on (`v6`, the default, which serves TypeScript and Python alike) and the folders that hold
  its source. See [Configuration](configuration.md).
- **A section headed "Duplicate check (toki)" in `CLAUDE.md` or `AGENTS.md`.** It directs the
  repository's coding sessions to run `toki check` before they propose a commit, sets out how
  to decide each finding, forbids any change without your approval, and says how to record
  the answers.

`toki setup` never commits: review the two files and commit them yourself. It ends by running
`toki status`, whose first line is either `ready` or the number of problems to fix, each
followed by its fix.

## 3. Run a first check

Make a change in the repository, then run:

```bash
toki check
```

The first check builds an index of the main branch and downloads the model weights, so it
takes a few minutes, and it says so. Later checks reuse the index and take seconds. The first
line of the output states what happened:

| First line | Meaning |
|---|---|
| `toki check: none` | No pair reached the cut, and no copy was proven. |
| `toki check: 2 findings` | Each finding follows; [Reading findings](findings.md) explains them. |
| `toki check: not checked: …` | The main branch holds no function large enough to compare with. |
| `toki check: failed while …` | The next line gives the reason and the fix. Your work was not checked. |

A check exits 0 whatever it finds, even when it fails, so it never stops a coding session.
Only a malformed command line or an unusable home directory makes it exit 2.

## 4. Let the coding sessions run it

From now on, a coding session that reads `CLAUDE.md` or `AGENTS.md` runs `toki check` itself,
in the background, once its code is what it means to commit. For each finding it reads both
sides and their history, decides `reuse`, `extract` or `keep` with evidence, and records the
decision with `toki answer`. Its report then lists every finding with its decision and asks
you whether each one names a real copy. Your answer is recorded too, in your words:

```bash
toki answer f-3c2a right --no-change
```

`toki history` counts the answers over the saved runs. [Reading findings](findings.md) covers
the decision rules and the answers in full.

## 5. Sweep the repository once

A check attributes to a change only the copies that the change makes. To list the copies
already present, run a sweep of the main branch, and keep its report outside every
repository:

```bash
toki sweep --rev main --out ~/reports/sweep.json
```

[Sweeping a repository](sweep.md) explains how to read the report and what to do with it.

## Upgrade or remove

```bash
uv tool install --reinstall git+https://github.com/redazzo/toki   # upgrade
uv tool uninstall toki                                            # remove
```

After an upgrade, run `toki setup` again in each repository: it keeps the existing
`.toki/config.toml` and replaces the toki section with the current text.

Removing the tool leaves its indexes and saved runs under `~/.local/share/toki` and the model
weights under `~/.cache/huggingface`. Delete them by hand to recover the space, and remove
`.toki/config.toml` and the toki section from each repository you set up.

The full guide is
[Install toki as a tool](https://github.com/redazzo/toki/blob/main/docs/guides/installing-toki.md).
