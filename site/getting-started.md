# Getting started

This page installs toki, sets up one repository and runs the first check. It takes a few
minutes, plus the download.

## What you need

- **Linux or another POSIX system.** Not Windows: toki locks its files with `flock`.
- **[uv](https://docs.astral.sh/uv/)** (`uv --version`). toki needs Python 3.12 or later;
  uv finds or downloads one by itself.
- **git** (`git --version`). toki only runs inside a git repository.
- **Disk and network.** The install downloads about 3 GB and takes about 5.5 GB on Linux:
  the embedding model runs on torch and transformers, and torch's Linux build bundles CUDA.
  The first check then downloads the model weights, about 1.2 GB, into
  `~/.cache/huggingface`.
- **The `claude` CLI, signed in** (`claude --version`). The default config asks Claude to
  judge each candidate pair through it, on your Claude subscription, so no API key is
  needed. Run `claude` once to sign in.
- **A TypeScript or Python repository.** toki reads `.ts`, `.mts`, `.cts`, `.tsx`, `.py` and
  `.pyi` files.

A GPU is optional. The model uses one when torch sees CUDA, and the CPU otherwise, more
slowly.

!!! note "The judge sends code to Anthropic"
    A check sends the pairs of code it compares to Anthropic, whose Claude model judges
    them. Before you run toki on a repository, make sure its code may go there. See
    [Where your code goes](privacy.md).

## 1. Install

```bash
uv tool install git+https://github.com/redazzo/toki
```

It ends with `Installed 1 executable: toki`. To stay on a release, name its tag:
`git+https://github.com/redazzo/toki@v0.2.0`.

If uv warns that its tool directory isn't on your `PATH`, run `uv tool update-shell` and
open a new shell. `toki --version` should print `toki 0.2.0`.

## 2. Set up a repository

```bash
cd path/to/repo
toki setup
```

`toki setup` finds the main branch and the source folders, then offers to write two
things, showing each and asking first:

- **`.toki/config.toml`**, the repository's own settings: which shipped config it builds on
  and where its source lives. See [Configuration](configuration.md).
- **A "Duplicate check (toki)" section in `CLAUDE.md` or `AGENTS.md`.** It tells the
  repository's coding sessions to run `toki check` after writing code, how to weigh each
  finding, to change nothing without your yes, and how to record their answers.

For a Python repository, run `toki setup --config v4` instead: the default config was made
for TypeScript, and `v4` adds Python's exclusions, a judge prompt that names no language, and
an instruction for the embedding model that leaves the judge fewer pairs. It is not the
default, and it needs a toki newer than `v0.2.0`, whose tag ships only `v0` to `v2`.

It never commits; review the two files and commit them yourself. It ends by running
`toki status`, whose first line is `ready`, or the number of problems to fix, each with
its fix.

## 3. Run the first check

Make a change in the repository, then:

```bash
toki check
```

The first check builds an index of the main branch and downloads the model weights, so it
takes a few minutes and says so. Later checks reuse the index. The first line tells you
what happened:

| First line | Meaning |
|---|---|
| `toki check: none` | No duplicate found. |
| `toki check: 2 findings` | Each finding follows. See [Reading findings](findings.md). |
| `toki check: not checked: …` | The main branch has no function big enough to compare with. |
| `toki check: failed while …` | The next line gives the reason and the fix. Your work was not checked. |

A check exits 0 whatever it finds, even when it fails, so it never stops a coding session.
Only a bad command line or home exits 2.

## Upgrade or remove

```bash
uv tool install --reinstall git+https://github.com/redazzo/toki   # upgrade
uv tool uninstall toki                                            # remove
```

Removing the tool leaves its indexes and saved runs under `~/.local/share/toki`, and the
model weights under `~/.cache/huggingface`. Delete them by hand if you want the space back,
and remove `.toki/config.toml` and the toki section from any repository you set up.

The full guide is
[Install toki as a tool](https://github.com/redazzo/toki/blob/main/docs/guides/installing-toki.md).
