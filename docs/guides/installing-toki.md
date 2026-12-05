---
kind: guide
status: current
updated: 2026-12-05
---

# Install toki as a tool

This guide installs toki on a machine as a command of its own, with no checkout, so that
`toki review` runs in any repository there; it also upgrades and removes it. Use it on each
machine where a person or a coding session will run the check. Working on toki itself
needs a checkout instead: the [README](../../README.md#setup). What the review does and
prints is in [Checking a diff](./checking-a-diff.md#check-uncommitted-work-in-one-command),
and moving a data directory in use onto a newer toki is in
[Upgrading toki](./upgrading-toki.md). This guide gives only the steps.

## Before you start

- A POSIX system, not Windows: toki locks its files with `flock`. It is developed and run on
  Linux.
- [uv](https://docs.astral.sh/uv/) — check with `uv --version`. toki needs Python 3.12 or
  later; uv finds one, or downloads one, by itself.
- git — check with `git --version`. The check runs only in a git repository.
- Access to `github.com/redazzo/toki`. The repository is private, so git must be able to
  read it as you — check with `git ls-remote https://github.com/redazzo/toki HEAD`, which
  prints one commit.
- Disk and network. On Linux the install downloads about 3 GB and takes about 5.5 GB on
  disk: torch and transformers, which run the embedding model, are core dependencies, and
  torch's default Linux build bundles the CUDA libraries. The first check then downloads
  the model's weights, about 1.2 GB for the shipped config `v2`, to the Hugging Face cache
  (`~/.cache/huggingface`); under `toki review` it shows no progress, so a first review is
  quiet for a few minutes. Later checks download nothing.
- A judge. The shipped configs `v1` and `v2` (`toki review` runs `v2`) judge through the
  `claude` CLI, on your Claude subscription, with no API key: it must be on the `PATH` and
  logged in — check with `claude --version`, and run `claude` once to log in. A config with
  `judge_backend = "api"` (the shipped `v0`, or one of your own) calls the Anthropic API
  instead and reads its key from `ANTHROPIC_API_KEY`, or from `CLAUDE_API_KEY` when that is
  not set or empty ([configuration](../reference/configuration.md)).
- A GPU is optional: the model runs on it when torch sees CUDA, else on the CPU, more slowly.
- A TypeScript repository to check. Only `.ts`, `.mts`, `.cts` and `.tsx` files are parsed.

**Where the judge may run.** The judge sends the pairs of code it compares to Anthropic.
That is cleared for a repository a Claude coding agent works on, under the terms accepted
for the account in use ([ADR-0007](../decisions/0007-claude-judges-for-any-target.md), as
[ADR-0020](../decisions/0020-judge-clearance-names-no-harness.md) amends it). toki cannot
check either condition. Before you run it by hand on a repository no Claude coding agent
works on, decide yourself that its code may go to Anthropic under that account (ADR-0020,
decision 3).

## Steps

### 1. Install the tool

From any directory:

```bash
uv tool install git+https://github.com/redazzo/toki
```

It builds toki from the main branch as it is now and ends with `Installed 1 executable:
toki`. The command names no extra: the model's packages come with every install. If git
reads GitHub over SSH only, give `git+ssh://git@github.com/redazzo/toki` instead.

No version is tagged yet. Once the first is, `v0.1.0`, this form will install that version
and stay on it:

```bash
uv tool install git+https://github.com/redazzo/toki@v0.1.0
```

### 2. Put `toki` on the `PATH`

uv puts the command in its tool directory (`uv tool dir --bin` prints it; `~/.local/bin` by
default). If step 1 warned that the directory is not on the `PATH`, run this and open a new
shell:

```bash
uv tool update-shell
```

`toki` must be on the `PATH` of the machine and the shell the coding sessions run in: the
instruction a repository gives its sessions names the bare command
([Add the check to a repository](./checking-a-diff.md#add-the-check-to-a-repository)).

### 3. Run the first check

In a repository with work to check:

```bash
cd path/to/repo
toki review
```

The first run in a repository downloads the weights (first time on the machine only) and
indexes the main branch's merge base, so it takes longer than later ones. It prints the
findings, `none`, `not checked`, or the step at which it failed open, and exits 0. Two
one-line reports mean the repository does not fit the defaults:

- `toki review: failed open at git: no main branch 'main', locally or on origin: nothing
  was checked; …` — the main branch has another name. Name it: `toki review --main master`.
- `toki review: warning: no file is under a source_roots directory (…)` — the check ran, but
  the repository keeps its source outside `src/`, which the shipped configs name. Give it a
  config of its own, as
  [Troubleshooting](./checking-a-diff.md#no-file-is-under-a-source_roots-directory-) in the
  checking guide says.

To have the repository's coding sessions run the check by themselves, add the instruction
`toki instructions` prints to its `CLAUDE.md` or `AGENTS.md`
([Add the check to a repository](./checking-a-diff.md#add-the-check-to-a-repository)).

## Check it worked

```bash
toki --version
```

prints `toki 0.1.0`, and `toki review` in a repository ends with findings or `none`, not
with `failed open`. The run is saved under `~/.local/share/toki/<repo>-<hash>/runs/`.

## Upgrade it

```bash
uv tool install --reinstall git+https://github.com/redazzo/toki
```

It fetches the main branch again and rebuilds the tool. (An install pinned to a tag moves
when you name a newer tag in its place.) The package version changes only at a release, so
`toki --version` may print the same number before and after.

A newer toki can upgrade a data directory's store in place and drop its indexes. Before the
first check after an upgrade, follow [Upgrading toki](./upgrading-toki.md), so that checks
do not fail open unnoticed.

## Undo it

```bash
uv tool uninstall toki
```

That removes the command and its packages. The runs and indexes stay in
`~/.local/share/toki`, and the weights in `~/.cache/huggingface`; delete them by hand.
Remove the "Duplicate check (toki)" section from any repository you added it to.

## Troubleshooting

### "toki: command not found"

uv's tool directory is not on the `PATH` of this shell. Do step 2. A coding session started
before the install keeps its old `PATH`; start it again.

### "… is not installed; toki's install is incomplete; reinstall it: …"

torch or transformers is missing, so the install is broken: both are core dependencies.
`toki review` shows it as `toki review: failed open at index: …`, exits 0 and saves the run
as `failed_open`, so a session goes on unchecked. Reinstall with the command the message
gives, the one under [Upgrade it](#upgrade-it).

### "no `claude` CLI on the PATH"

The config judges through the `claude` CLI and the shell cannot find it; the check fails
open. Install the CLI, log in by running `claude` once, and run the check again.

### "ANTHROPIC_API_KEY is not set (nor CLAUDE_API_KEY)"

The config has `judge_backend = "api"` and no key is set. Set one of the two variables, or
use a config that judges through the CLI (`v2`, the default).

### The install fails with a git authentication error

git cannot read the private repository. Check `git ls-remote
https://github.com/redazzo/toki HEAD`; log git in to GitHub (`gh auth setup-git`, say), or
use the SSH form in step 1.

## Related docs

- [Checking a diff](./checking-a-diff.md) — what `toki review` does, prints and saves; adding
  the check to a repository; more troubleshooting
- [Upgrading toki](./upgrading-toki.md) — a data directory in use, after an upgrade
- [Configuration](../reference/configuration.md) — the shipped configs and a config of your
  own
- [Architecture](../reference/architecture.md) — where code leaves the machine
