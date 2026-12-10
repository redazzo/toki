---
kind: guide
status: current
updated: 2026-12-10
---

# Install toki as a tool

This guide installs toki on a machine as a command of its own, with no checkout, so that
`toki check` runs in any repository there; it also sets up a first repository, upgrades the
tool and removes it. Use it on each machine where a person or a coding session will run the
check. Working on toki itself needs a checkout instead: the [README](../../README.md#setup).
What the check does and prints is in
[Checking a diff](./checking-a-diff.md#check-uncommitted-work-in-one-command), and moving
onto a newer toki is in [Upgrading toki](./upgrading-toki.md). This guide gives only the
steps.

## Before you start

- A POSIX system, not Windows: toki locks its files with `flock`. It is developed and run on
  Linux.
- [uv](https://docs.astral.sh/uv/) — check with `uv --version`. toki needs Python 3.12 or
  later; uv finds one, or downloads one, by itself.
- git — check with `git --version`. toki runs only in a git repository.
- Disk and network. On Linux the install downloads about 3 GB and takes about 5.5 GB on
  disk: torch and transformers, which run the embedding model, are core dependencies, and
  torch's default Linux build bundles the CUDA libraries. The first index build then
  downloads the model's weights, about 1.2 GB for the shipped config `v2`, to the Hugging
  Face cache (`~/.cache/huggingface`). Later runs download nothing.
- A judge. The shipped configs `v1` to `v5` (`v2` is the default) judge through the
  `claude` CLI, on your Claude subscription, with no API key: it must be on the `PATH` and
  logged in — check with `claude --version`, and run `claude` once to log in. A config with
  `judge_backend = "api"` (the shipped `v0`, or one of your own) calls the Anthropic API
  instead and reads its key from `ANTHROPIC_API_KEY`, or from `CLAUDE_API_KEY` when that is
  not set or empty ([configuration](../reference/configuration.md)).
- A GPU is optional: the model runs on it when torch sees CUDA, else on the CPU, more slowly.
- A TypeScript or Python repository to check. Only `.ts`, `.mts`, `.cts`, `.tsx`, `.py` and
  `.pyi` files are parsed.

**The judge sends code to Anthropic.** `toki check` and `toki sweep` send the pairs of code
they compare to Anthropic, whose Claude model judges each pair. That is cleared for a
repository a Claude coding agent works on, under the terms accepted for the account in use;
toki cannot check either condition, so before you run it by hand on any other repository,
decide yourself that its code may go to Anthropic under that account. The full rule is in
[where code leaves the machine](../reference/architecture.md#where-code-can-leave-the-machine).

## Steps

### 1. Install the tool

From any directory:

```bash
uv tool install git+https://github.com/redazzo/toki
```

It builds toki from the main branch as it is now and ends with `Installed 1 executable:
toki`. The command names no extra: the model's packages come with every install. Where
HTTPS to GitHub is blocked, give `git+ssh://git@github.com/redazzo/toki` instead.

To install a tagged version and stay on it, name its tag; `v0.4.0` is the latest:

```bash
uv tool install git+https://github.com/redazzo/toki@v0.4.0
```

### 2. Put `toki` on the `PATH`

uv puts the command in its tool directory (`uv tool dir --bin` prints it; `~/.local/bin` by
default). If step 1 warned that the directory is not on the `PATH`, run this and open a new
shell:

```bash
uv tool update-shell
```

`toki` must be on the `PATH` of the machine and the shell the coding sessions run in: the
section a repository gives its sessions names the bare command. `toki` alone prints a start
guide to the commands.

### 3. Set up a repository

In the repository to check:

```bash
cd path/to/repo
toki setup
```

It offers the repository's `.toki/config.toml` and the toki section of `CLAUDE.md` or
`AGENTS.md`, asking before it writes each, and never commits. It ends with the checks of
`toki status`: its first line says `ready`, or how many problems to fix first, each with its
fix. What the two files hold is in
[Add the check to a repository](./checking-a-diff.md#add-the-check-to-a-repository), and how
`toki setup` finds the source folders in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy).
For a Python repository, run `toki setup --config v5`: the config then extends `v5`, which
leaves out Python's tests, stubs, numbered migrations and build output, whose judge prompt
names no language, and which puts a task instruction in front of the code it embeds, so the
judge gets fewer pairs; the default `v2` was made for TypeScript, and `v5` is not the default
([shipped versions](../reference/configuration.md#versions)). `v5` needs toki 0.4.0 or
later: on an older pin the command exits 2. A repository set up with `v4` keeps working, but `v4`
leaves out every Python file under a folder named `build` or `migrations`; move it to `v5` by
changing `extends` in its `.toki/config.toml` (its next check builds a new index).

### 4. Run the first check

With some work in the repository:

```bash
toki check
```

The first check builds the index of the main branch's merge base, and downloads the weights
the first time on the machine, so it takes a few minutes; it says so on stderr. Its first
line is `toki check: none`, the findings, `not checked`, or `failed while …` with the reason
and its fix under it ([Troubleshooting](./checking-a-diff.md#troubleshooting) in the
checking guide). It exits 0 either way.

## Check it worked

```bash
toki --version
```

prints `toki` and its version (`toki 0.4.0` at the `v0.4.0` tag); `toki status` in the
repository starts `toki status: ready`; and `toki check` ends with findings or `none`, not
with `failed`. The run is saved in the folder its last lines name, under the home
(`~/.local/share/toki` by default).

## Upgrade it

```bash
uv tool install --reinstall git+https://github.com/redazzo/toki
```

It fetches the main branch again and rebuilds the tool. (An install pinned to a tag moves
when you name a newer tag in its place.) The package version changes only at a release, so
`toki --version` may print the same number before and after. A newer toki may refuse the
store an older one made; follow [Upgrading toki](./upgrading-toki.md).

## Undo it

```bash
uv tool uninstall toki
```

That removes the command and its packages. The runs and indexes stay under the home
(`~/.local/share/toki`, or `TOKI_HOME`), and the weights in `~/.cache/huggingface`; delete
them by hand. Remove `.toki/config.toml` and the "Duplicate check (toki)" section from any
repository you set up.

## Troubleshooting

### "toki: command not found"

uv's tool directory is not on the `PATH` of this shell. Do step 2. A coding session started
before the install keeps its old `PATH`; start it again.

### "… is not in a git working tree: run toki inside a repository, or name one with -C PATH"

toki runs on a git repository: `cd` into one, or name it with `-C PATH`.

### "… is not installed; toki's install is incomplete; reinstall it: …"

torch or transformers is missing, so the install is broken: both are core dependencies.
`toki check` reports it as a failed check and exits 0, so a session goes on unchecked.
Reinstall with the command the message gives, the one under [Upgrade it](#upgrade-it); in a
checkout of toki, run `uv sync`.

### "the `claude` command is not on the PATH, and this config judges through it: …"

The config judges through the `claude` CLI and the shell cannot find it. Install Claude Code
and sign in by running `claude` once, or judge through the API as the message says. `toki
status` reports the same under `judge`. When the reason instead ends "run `claude -p hello`
to see whether Claude Code works and is signed in", the CLI is logged out or over its usage
limit: run that, then check again.

### "no Anthropic API key: ANTHROPIC_API_KEY is not set (nor CLAUDE_API_KEY); …"

The config has `judge_backend = "api"` and no key is set. Set one of the two variables, or
judge through the CLI with `judge_backend = "cli"` in the repository's `.toki/config.toml`.

## Related docs

- [Checking a diff](./checking-a-diff.md) — what `toki check` does, prints and saves; adding
  the check to a repository; more troubleshooting
- [Upgrading toki](./upgrading-toki.md) — after an upgrade
- [Configuration](../reference/configuration.md) — the shipped configs and a repository's
  own config
- [Architecture](../reference/architecture.md) — where code leaves the machine
