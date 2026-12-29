# Getting started

This guide walks you through installing toki, configuring a repo, sweeping an existing
codebase, running your first diff check, and wiring it into your coding agents. Excluding
downloads, setup takes a few minutes.

## Prerequisites

- **Linux or another POSIX OS.** Windows is not supported (toki uses `flock` for file
  locking).
- **[uv](https://docs.astral.sh/uv/)** (`uv --version`). toki requires Python 3.12+, which uv
  handles automatically.
- **git** (`git --version`). toki only runs inside a Git repository.
- **Disk space and network access.** The installer takes only what your machine needs: on
  Linux ~5.5 GB to run the model on an NVIDIA card (torch's build for it bundles CUDA),
  ~1.1 GB to run it on the CPU, or ~130 MB if you only use a hosted model. With a local
  model, your first check downloads ~1.2 GB of model weights into `~/.cache/huggingface`.
- **A TypeScript or Python repo.** toki parses `.ts`, `.mts`, `.cts`, `.tsx`, `.py`, and
  `.pyi` files.

A GPU is optional: a local model uses CUDA if torch detects it, and runs on the CPU
otherwise. On a
CPU the first index of a repository is slow (about 14 minutes for a 290-file repo on 4 cores
in one measurement, and over an hour for one with long functions); checks after that take
seconds. Under
the default config, no source code ever leaves your machine
([Where your code goes](privacy.md)).

## 1. Install

```bash
curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh
```

The installer asks one question: should the embedding model run on this machine (the
default: no code leaves it) or at a hosted service your config names? For a local model on
Linux it then looks for an NVIDIA card, and installs the CPU-only torch when there is none.
It prints the `uv tool install` command it runs.

In CI or a coding session nobody can answer, so it keeps what an earlier install chose,
or installs for a local model. To choose there, pass the answers: `… | sh -s -- --remote`,
or `--local` with `--gpu` or `--cpu`. `--ref <tag>` pins a release after `v0.11.0`.

When finished, you'll see `Installed 1 executable: toki`. If you installed for a hosted
model, name the service in your repo's config ([Configuration](configuration.md)).

If uv warns that its tool directory isn't on your `PATH`, run `uv tool update-shell` and open
a new terminal. Verify the install with `toki --version` (e.g., `toki 0.11.0`).

## 2. Configure your repo

```bash
cd path/to/repo
toki setup
```

`toki setup` detects your main branch and source directories (the top-level `src`, `lib`,
`app`, `apps`, `packages` or `source` it finds), then previews up to four files and asks
for a yes before writing each one, saying whether it will create the file, add the toki
section, or replace the one there. If your repo has both `CLAUDE.md` and `AGENTS.md` and
neither holds a toki section (or both do), or neither exists, it first asks which file gets
the section:

- **`.toki/config.toml`**: Your repo's config, extending the default shipped config `v6` (`v6-cpu` on a machine installed with the CPU-only torch)
  (which works for both TypeScript and Python) and listing your source roots. If it finds
  none of those folders, it lists none, and `toki status` says what that means. See
  [Configuration](configuration.md).
- **A "Duplicate check (toki)" section in `CLAUDE.md` or `AGENTS.md`**: About 20 lines that
  tell your coding agent to run `toki check` before proposing a commit, follow the rules it
  prints, decide what to do about each finding, code changes included, and report what it
  changed or would change. The rules themselves ship with toki and arrive with each check's
  findings, so they stay current without editing your repo.
- **Two Claude Code skills in `.claude/skills/`** (with `CLAUDE.md` only): `toki-check` runs
  the check and follows the rules it prints. `toki` picks the command for anything else and
  has the steps of a whole-repo sweep. Skip both with `--no-skill`.

`toki setup` never commits automatically—review and commit the files it wrote, so every
clone of your repo has them (its `next:` line names them); nothing needs adding to
`.gitignore`. It finishes by running `toki status`, which prints either `ready` or a list of
issues with fixes. On a new machine it also says the model is not downloaded yet and no
index is made yet: that is expected, and the next step does both.

## 3. Sweep an existing codebase first

If your repo already has code, start with a sweep. It is also what downloads the model
weights and makes the first index, so it takes a few minutes. `toki check` only flags duplication that a
diff introduces, so clones already sitting in the codebase stay invisible to it. A sweep of
your main branch lists them, so you can decide which to consolidate before checks take over
for new code. Save the report outside any repo:

```bash
toki sweep --rev main --out ~/reports/sweep.json
```

The sweep makes the index of your main branch, which your first check then reuses when
your branch starts from the same commit. A sweep reads only the commit it sweeps, so commit
your work first if you want it included. See [Sweeping a repository](sweep.md) to learn how
to read and act on the report. For a new repo with little code, skip this step.

## 4. Run your first check

Make a change in your repo, then run:

```bash
toki check
```

`toki check` checks the work on your branch, committed or not, against the commit where your
branch left the main branch. If you skipped the sweep, the first run downloads the model
weights and makes an index of that commit, which takes a few minutes. Subsequent checks
reuse the index and finish in seconds. The first line summarizes the result, and the second
names the commit and main branch it compared with:

| First line | Meaning |
|---|---|
| `toki check: none` | No pair reached the cut, and no copy was proven. |
| `toki check: 2 findings` | Findings are listed below; see [Reading findings](findings.md). |
| `toki check: not checked: …` | The commit your work is compared with has no function large enough to compare against. |
| `toki check: failed while …` | The next line explains the cause and fix. Your diff was not checked. |

`toki check` always exits `0`—even on failure, or outside a repo—so it never blocks a coding
session. Only a malformed command line or an unusable home (the folder where toki keeps
indexes and saved runs) returns exit code `2`. The other commands exit `2` outside a repo
([exit codes](commands.md#exit-codes)).

## 5. Let coding agents run checks

Once `CLAUDE.md` or `AGENTS.md` is updated, your coding agent will run `toki check` in the
background whenever code is ready to commit. When there are findings, the check's output ends
with the rules, and the agent follows them: for each finding, it inspects both sides and their
git history, decides `reuse`, `extract`, or `keep` with supporting evidence, makes the change
if one is called for, and logs its decision via `toki answer`. It doesn't ask you first; to
require your approval, say so in the same file, outside the toki section. To read the rules
yourself, run `toki instructions --decide`.

In its final report, the agent lists what it changed or would change because of a finding, and
how many it kept. You don't need to review findings, but you can record your own verdict on
one (it needs `copy` or `not-copy`) with:

```bash
toki answer f-3c2a copy --no-change
```

Run `toki history` to see aggregated stats across saved runs. See
[Reading findings](findings.md) for the full rules.

## Upgrade or uninstall

```bash
curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh   # upgrade: run the installer again
uv tool uninstall toki-check                                                     # uninstall
```

The package was renamed `toki-check` after `v0.11.0` (the command is still `toki`). If the
upgrade ends with `error: Executable already exists: toki`, yours is older: run
`uv tool uninstall toki`, then upgrade again. An install pinned to `v0.11.0` or an older
tag is likewise uninstalled with `uv tool uninstall toki`; `uv tool list` shows which you
have.

After upgrading, re-run `toki setup` in each repo: it preserves your `.toki/config.toml` and
updates the toki section and skills to the latest version. The rules need no re-run: they
come from the installed toki with each check.

Uninstalling leaves indexes and saved runs in toki's home and model weights in
`~/.cache/huggingface`. The home is `--home` if you gave one, else `$TOKI_HOME`, else
`$XDG_DATA_HOME/toki`, else `~/.local/share/toki`; `toki status` names each repo's folder
in it. Delete those folders manually to reclaim disk space, and remove `.toki/config.toml`,
the toki section, `.claude/skills/toki-check/` and `.claude/skills/toki/` from your repos. The home grows by a small
folder per check, which toki never deletes, plus the latest indexes of the last five
commits it indexed.

For full details, see
[Install toki as a tool](https://github.com/redazzo/toki/blob/main/docs/guides/installing-toki.md).
