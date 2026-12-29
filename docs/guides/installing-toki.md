---
kind: guide
status: current
updated: 2026-12-28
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
- Disk and network. What the install takes depends on two answers the install script
  settles (step 1), measured on Linux on 2026-12-27:

  | Where the embedding model runs | Installed | On disk |
  |---|---|---|
  | On this machine, with an NVIDIA card | torch's default build, which bundles the CUDA libraries, and transformers | about 5.5 GB |
  | On this machine, without one | the CPU-only torch, and transformers | about 1.1 GB |
  | At a hosted service a config names | neither | about 130 MB |

  With a local model, making the first index then downloads its weights, about 1.2 GB for
  the shipped config `v6` and about 0.3 GB for `v6-cpu`, to the Hugging Face cache (`~/.cache/huggingface`). Later runs
  download nothing.
- A GPU is optional: a local model runs on it when torch sees CUDA, else on the CPU, where the
  first index of a repository is much slower ([below](#what-a-local-model-costs-on-a-cpu)).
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
curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh
```

The [install script](../../install.sh) installs only what the machine needs. It settles two
things, says what it chose, prints the one `uv tool install` command it runs, and runs it:

- **Where the embedding model runs.** It asks: on this machine (the default: no code leaves
  it), or at a hosted service a repository's config names (code goes there, and the install
  carries no torch or transformers).
- **Which torch, for a local model on Linux.** It looks for an NVIDIA card (a working
  `nvidia-smi`, or the driver under `/proc`): with one it installs torch's default build,
  which runs on the card; without one, the CPU-only build (the `local-cpu` extra, which
  takes torch alone from PyTorch's CPU index and every other package from PyPI).

It builds toki from the main branch as it is now; uv says `Installed 1 executable: toki`,
and the script ends with the next step. To read the script first, download it and run
`sh install.sh`.

**Where nobody can answer** (CI, a coding session, a container build: its output is not a
terminal), it does not ask. It keeps what a toki already installed there was installed for;
with none, it installs for a local model and checks for the card. Give the
answers as options to be sure of them, after `sh -s --`:

```bash
curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh -s -- --remote
```

| Option | Variable | What it settles |
|---|---|---|
| `--local`, `--remote` | `TOKI_MODELS=local` or `remote` | Where the model runs |
| `--gpu`, `--cpu` | `TOKI_TORCH=gpu` or `cpu` | Which torch, in place of the look for a card |
| `--ref REF` | | A tag, branch or commit in place of the main branch; without it, a toki pinned by an earlier `--ref` stays on its pin, and `--ref main` leaves the pin |
| `--dry-run` | | Print the command and run nothing |

An option wins over its variable. Run again with no option, the script upgrades toki and
keeps both answers of the install it finds: where the model runs, and which torch, whatever
card it sees, and the tag a `--ref` pinned it to. It reads them from the extra in the receipt uv wrote, so a toki installed
with no extra (the plain command of older guides), or one whose install was cut off, has no
answers to keep and is installed for a local model. Run it with an option to change one: `--gpu` on a machine that gains a card,
`--local` to move from a hosted model to a local one.

The commands it runs, to run one by hand (where HTTPS to GitHub is blocked, give
`git+ssh://git@github.com/redazzo/toki` instead). The script adds
`--reinstall-package toki-check` to each, which fetches the branch again, so add it to
upgrade an install (and `--reinstall-package torch` to change torch's build). The CPU extra works only
through uv: pip ignores the index it names and installs torch's default build:

```bash
# a local model, with an NVIDIA card (or off Linux)
uv tool install "toki-check[local] @ git+https://github.com/redazzo/toki"
# a local model, Linux without a card
uv tool install "toki-check[local-cpu] @ git+https://github.com/redazzo/toki"
# a hosted model only (the `hosted` extra adds no package: it records the choice)
uv tool install "toki-check[hosted] @ git+https://github.com/redazzo/toki"
```

To install a tagged version and stay on it, name its tag with `--ref`, or after the address
(`…/toki@<tag>`). That holds for tags after `v0.11.0`, the latest now. `v0.11.0` and older
tags name the package `toki` and have no `local` extra, so the script cannot install one:
use `uv tool install git+https://github.com/redazzo/toki@v0.11.0`, which carries torch and
transformers.

After an install for a hosted model, a repository's `.toki/config.toml` must name the
service ([hosted embedders](../reference/configuration.md#hosted-embedders)): the shipped
configs name a local model, which `toki status` then reports as a problem with its fix.
The config `toki setup` writes there holds the keys to fill in, as comments (step 3).

#### What a local model costs on a CPU

Without an NVIDIA card the script installs the CPU-only torch, and a local model embeds on
the CPU. (Give `--cpu` only where there is no card to use: on a machine with one, that
build still embeds on the CPU.) toki works the same, more slowly, and what is slow is the first index of a
repository, which embeds all of its code. So with the CPU-only
torch toki runs under the shipped config `v6-cpu` by default, not `v6`: a smaller embedding
model with a cut of its own, whose first index took 1 to 3 minutes for hono, TanStack Query
and toki and 4 to 9 for redis-py on 4 cores
([configuration reference](../reference/configuration.md#versions)). `toki setup` writes it
into the repository's `.toki/config.toml`, so once that file is committed everyone who uses
the repository runs the smaller model, on a GPU too; `toki setup --config v6` writes `v6`
instead. Under `v6`, measured once on 4 CPU cores with no GPU (2026-12-27; rough figures, not an experiment):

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
The config also holds a few commented lines, the keys that would name a hosted service in
place of the local model. A toki installed without a local model's packages needs them:
take the `# ` off and fill in the service's address, the model and the variable that holds
your key; until then `toki status` reports a problem, and a check fails open. With a local
model, leave them as they are.
The config extends the default `v6` (`v6-cpu` with the CPU-only torch), which serves TypeScript and Python alike: it leaves
out both languages' tests, stubs, generated code, numbered migrations and build output, and,
under `v6`, puts a task instruction in front of the code it embeds
([shipped versions](../reference/configuration.md#versions)). `v6` needs a toki newer than
0.5.0, and `v6-cpu` one from 2026-12-28 or later: on an older pin the command exits 2, so a
committed config that extends `v6-cpu` needs everyone who uses the repository on such a toki. A repository set up with an older version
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

Run the install script again (step 1); with no option it keeps the earlier answers. It
fetches the main branch again and builds the tool anew. (An install pinned to a tag stays
on it, and moves when you name a newer tag with `--ref`.) The plain command older versions of this guide gave,
`uv tool install --reinstall git+https://github.com/redazzo/toki`, now installs toki
without the local model's packages, and so does `uv tool upgrade toki-check` on an install
that command made. The package version changes only at a release, so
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

### "… is not installed; this install has no packages for a local model; …"

The config names a local model, and torch or transformers is missing: toki was installed
for hosted models, or upgraded with the plain command an older guide gave.
`toki check` reports it as a failed check and exits 0, so a session goes on unchecked.
Run the command the message gives, the install script with `--local` (step 1); in a
checkout of toki, run `uv sync`. Or name a hosted model in the config.

## Related docs

- [Checking a diff](./checking-a-diff.md) — what `toki check` does, prints and saves; adding
  the check to a repository; more troubleshooting
- [Upgrading toki](./upgrading-toki.md) — after an upgrade
- [Configuration](../reference/configuration.md) — the shipped configs and a repository's
  own config
- [Architecture](../reference/architecture.md) — where code leaves the machine
