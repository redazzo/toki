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
- **Disk space and network access.** Installing downloads ~3 GB and uses ~5.5 GB on Linux
  (torch's Linux build bundles CUDA). Your first check downloads ~1.2 GB of model weights
  into `~/.cache/huggingface`.
- **A TypeScript or Python repo.** toki parses `.ts`, `.mts`, `.cts`, `.tsx`, `.py`, and
  `.pyi` files.

A GPU is optional: toki uses CUDA if torch detects it, and falls back to CPU otherwise. Under
the default config, no source code ever leaves your machine
([Where your code goes](privacy.md)).

## 1. Install

```bash
uv tool install git+https://github.com/redazzo/toki
```

When finished, you'll see `Installed 1 executable: toki`. To pin a specific release, append
the tag: `git+https://github.com/redazzo/toki@v0.9.0`.

If uv warns that its tool directory isn't on your `PATH`, run `uv tool update-shell` and open
a new terminal. Verify the install with `toki --version` (e.g., `toki 0.9.0`).

## 2. Configure your repo

```bash
cd path/to/repo
toki setup
```

`toki setup` detects your main branch and source directories, then previews up to three
files and asks for confirmation before writing each one:

- **`.toki/config.toml`**: Your repo's config, extending the default `v6` preset (which works
  for both TypeScript and Python) and listing your source roots. See
  [Configuration](configuration.md).
- **A "Duplicate check (toki)" section in `CLAUDE.md` or `AGENTS.md`**: About 20 lines that
  tell your coding agent to run `toki check` before proposing a commit, follow the decision
  rules it prints, list every finding in its report, and change nothing without your
  approval. The rules themselves ship with toki and arrive with each check's findings, so
  they stay current without editing your repo.
- **A Claude Code skill, `.claude/skills/toki-check/SKILL.md`** (with `CLAUDE.md` only):
  Runs the check and follows the rules it prints. It holds no rules of its own. Skip it with
  `--no-skill`.

`toki setup` never commits automatically—review and commit the files yourself. It finishes
by running `toki status`, which prints either `ready` or a list of issues with fixes.

## 3. Sweep an existing codebase first

If your repo already has code, start with a sweep. `toki check` only flags duplication that a
diff introduces, so clones already sitting in the codebase stay invisible to it. A sweep of
your main branch lists them, so you can decide which to consolidate before checks take over
for new code. Save the report outside any repo:

```bash
toki sweep --rev main --out ~/reports/sweep.json
```

The sweep also builds the index of your main branch, which your first check then reuses when
your branch starts from the same commit. See [Sweeping a repository](sweep.md) to learn how
to read and act on the report. For a new repo with little code, skip this step.

## 4. Run your first check

Make a change in your repo, then run:

```bash
toki check
```

If you skipped the sweep, the first run downloads the model weights and builds an index of
your main branch, which takes a few minutes. Subsequent checks reuse the index and finish in seconds. The first line
summarizes the result:

| First line | Meaning |
|---|---|
| `toki check: none` | No matches passed the threshold, and no duplication was proven. |
| `toki check: 2 findings` | Findings are listed below; see [Reading findings](findings.md). |
| `toki check: not checked: …` | The main branch has no functions large enough to compare against. |
| `toki check: failed while …` | The next line explains the cause and fix. Your diff was not checked. |

`toki check` always exits `0`—even on failure—so it never blocks a coding session. Only a
malformed CLI command or an unusable home directory returns exit code `2`.

## 5. Let coding agents run checks

Once `CLAUDE.md` or `AGENTS.md` is updated, your coding agent will run `toki check` in the
background whenever code is ready to commit. When there are findings, the check's output ends
with the decision rules, and the agent follows them: for each finding, it inspects both units
and their git history, decides `reuse`, `extract`, or `keep` with supporting evidence, and
logs its decision via `toki answer`. To read the rules yourself, run
`toki instructions --decide`.

In its final report, the agent lists every finding and asks you whether each one is a genuine
clone. Record your own verdict with:

```bash
toki answer f-3c2a right --no-change
```

Run `toki history` to see aggregated stats across saved runs. See
[Reading findings](findings.md) for the full decision protocol.

## Upgrade or uninstall

```bash
uv tool install --reinstall git+https://github.com/redazzo/toki   # upgrade
uv tool uninstall toki                                            # uninstall
```

After upgrading, re-run `toki setup` in each repo: it preserves your `.toki/config.toml` and
updates the agent instructions and skill to the latest version. The decision rules need no
re-run: they come from the installed toki with each check.

Uninstalling leaves indexes and saved runs in `~/.local/share/toki` and model weights in
`~/.cache/huggingface`. Delete those directories manually to reclaim disk space, and remove
`.toki/config.toml`, the toki section and `.claude/skills/toki-check/` from your repos.

For full details, see
[Install toki as a tool](https://github.com/redazzo/toki/blob/main/docs/guides/installing-toki.md).
