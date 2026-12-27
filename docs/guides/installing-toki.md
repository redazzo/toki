---
kind: guide
status: current
updated: 2026-12-27
---

# Install toki as a tool

This guide installs toki on a machine as a command of its own, with no checkout, so that
`toki check` runs in any repository there; it also sets up a first repository, upgrades the
tool and removes it. Use it on each machine where a person or a coding session will run the
check. Working on toki itself needs a checkout instead: the [README](../../README.md#setup).
What the check does and prints is in
[Checking a diff](./checking-a-diff.md#check-your-work-in-one-command), and moving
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
  torch's default Linux build bundles the CUDA libraries. Making the first index then
  downloads the model's weights, about 1.2 GB for the shipped config `v6`, to the Hugging
  Face cache (`~/.cache/huggingface`). Later runs download nothing.
- A GPU is optional: the model runs on it when torch sees CUDA, else on the CPU, where the
  first index of a repository is much slower ([below](#a-smaller-install-for-a-machine-with-no-gpu)).
- A TypeScript or Python repository to check. Only `.ts`, `.mts`, `.cts`, `.tsx`, `.py` and
  `.pyi` files are parsed.

**No code leaves the machine** under the shipped configs: `toki check` and `toki sweep`
make no model call but the embedding model's, and the shipped configs' model runs locally.
A config that names a hosted embedding model sends code to it
([where code leaves the machine](../reference/architecture.md#where-code-can-leave-the-machine)).

## Steps

### 1. Install the tool

From any directory:

```bash
uv tool install git+https://github.com/redazzo/toki
```

It builds toki from the main branch as it is now and ends with `Installed 1 executable:
toki`. The command names no extra: the model's packages come with every install. Where
HTTPS to GitHub is blocked, give `git+ssh://git@github.com/redazzo/toki` instead.

To install a tagged version and stay on it, name its tag; `v0.11.0` is the latest:

```bash
uv tool install git+https://github.com/redazzo/toki@v0.11.0
```

#### A smaller install for a machine with no GPU

On Linux, most of the install is the CUDA libraries in torch's default build, which a
machine with no NVIDIA GPU never uses. Naming PyTorch's CPU index leaves them out: the
install takes about 1.1 GB on disk, not 5.5 GB.

```bash
uv tool install --index https://download.pytorch.org/whl/cpu git+https://github.com/redazzo/toki
```

Use it only where there is no GPU to use: on a machine with one, this build still embeds
on the CPU. toki works the same, more slowly, and what is slow is the first index of a
repository, which embeds all of its code. Measured once on 4 CPU cores with no GPU, under
`v6` (2026-12-27; rough figures, not an experiment):

| Repository | First index | A check once the index is made |
|---|---|---|
| hono (289 files, about 1,060 functions and blocks) | about 14 minutes | about 14 seconds |
| toki (89 files, about 1,400 functions and blocks) | not finished after 69 minutes | not measured |

On a GPU the same index of hono took 33 to 107 seconds
([white paper](https://redazzo.github.io/toki/white-paper.html)). The first index is made
once for a commit and then reused, and it runs outside the check's time budget, so a slow
one delays the first check and does not make it fail. Long functions cost the most. Where
that wait is too long, a config can name a
[hosted embedding service](../reference/configuration.md#hosted-embedders), which sends
the code to that service.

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

It offers the repository's `.toki/config.toml`, the toki section of `CLAUDE.md` or
`AGENTS.md`, and, with `CLAUDE.md`, the skills `toki-check` and `toki` in `.claude/skills/`, asking
before it writes each, and never commits. It ends with the checks of
`toki status`: its first line says `ready`, or how many problems to fix first, each with its
fix; on a new machine it says the model is not downloaded yet and no index is made yet,
which the first check or sweep does. What the files hold is in
[Add the check to a repository](./checking-a-diff.md#add-the-check-to-a-repository), and how
`toki setup` finds the source folders in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy).
The config extends the default `v6`, which serves TypeScript and Python alike: it leaves
out both languages' tests, stubs, generated code, numbered migrations and build output, and
puts a task instruction in front of the code it embeds
([shipped versions](../reference/configuration.md#versions)). `v6` needs a toki newer than
0.5.0: on an older pin the command exits 2. A repository set up with an older version
(`v2` to `v5`) keeps working, its judge keys ignored with a warning; move it to `v6` by
changing `extends` in its `.toki/config.toml`
([Upgrading toki](./upgrading-toki.md)).

`toki setup` never commits. Commit what it wrote (`.toki/config.toml`, the toki section and
the skills), so that every clone of the repository has them; its last lines name the files.
Nothing goes in `.gitignore`: toki keeps its indexes and runs under its home, outside the
repository by default, and a home inside it ignores itself.

### 4. Run the first check

With some work in the repository:

```bash
toki check
```

The first check makes the index of the commit your work is compared with (where your branch
left the main branch), and downloads the weights the first time on the machine, so it takes
a few minutes; it says so on stderr. Later checks take under a minute. Its first line is
`toki check: none`, the findings, `not checked`, or `failed while …` with the reason and its
fix under it ([Troubleshooting](./checking-a-diff.md#troubleshooting) in the checking guide).
It exits 0 either way.

## Check it worked

```bash
toki --version
```

prints `toki` and its version (`toki 0.11.0` at the `v0.11.0` tag); `toki status` in the
repository starts `toki status: ready`; and `toki check` ends with findings or `none`, not
with `failed`. The run is saved in the folder its `Run saved in` line names (with findings,
the rules follow that line), under the home (`~/.local/share/toki` by default).

## Upgrade it

```bash
uv tool install --reinstall git+https://github.com/redazzo/toki
```

It fetches the main branch again and builds the tool anew. (An install pinned to a tag moves
when you name a newer tag in its place.) The package version changes only at a release, so
`toki --version` may print the same number before and after; each saved run's `run.json`
records the commit the tool was installed from (`toki_build`). A newer toki may refuse the
store an older one made; follow [Upgrading toki](./upgrading-toki.md).

## Undo it

```bash
uv tool uninstall toki-check
```

That removes the command and its packages. The distribution was renamed `toki-check` after
`v0.11.0`: a toki installed from that tag or an older one is removed with
`uv tool uninstall toki` instead, and `uv tool list` shows which you have. The indexes and saved runs stay in the home,
and the weights in `~/.cache/huggingface`; delete them by hand. The home is the folder
`--home` named, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`;
`toki status` names a repository's own folder in it, on its `home:` line, so run it before
you uninstall if you are unsure. Remove `.toki/config.toml`, the `## Duplicate check (toki)`
section, `.claude/skills/toki-check/` and `.claude/skills/toki/` from any repository you set up. To remove toki from
one repository only, see [Checking a diff](./checking-a-diff.md#undo-it).

The home grows by one small folder per check, kept for good, and by the indexes, of which
toki keeps the latest for each of the last five commits it indexed
([what a run saves](./checking-a-diff.md#what-a-run-saves)).

## Troubleshooting

### "toki: command not found"

uv's tool directory is not on the `PATH` of this shell. Do step 2. A coding session started
before the install keeps its old `PATH`; start it again.

### "… is not in a git repository: run toki inside a repository, or name one with -C PATH"

toki runs on a git repository: `cd` into one, or name it with `-C PATH`.

### "… is not installed; toki's install is incomplete; reinstall it: …"

torch or transformers is missing, so the install is broken: both are core dependencies.
`toki check` reports it as a failed check and exits 0, so a session goes on unchecked.
Reinstall with the command the message gives, the one under [Upgrade it](#upgrade-it); in a
checkout of toki, run `uv sync`.

## Related docs

- [Checking a diff](./checking-a-diff.md) — what `toki check` does, prints and saves; adding
  the check to a repository; more troubleshooting
- [Upgrading toki](./upgrading-toki.md) — after an upgrade
- [Configuration](../reference/configuration.md) — the shipped configs and a repository's
  own config
- [Architecture](../reference/architecture.md) — where code leaves the machine
