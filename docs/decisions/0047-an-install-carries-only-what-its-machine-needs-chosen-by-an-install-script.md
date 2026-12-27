---
kind: decision
date: 2026-12-27
status: current
---

# ADR-0047: An install carries only what its machine needs, and an install script chooses

- **Status:** Accepted (2026-12-27), on the user's request that day that the installation
  check or ask for an NVIDIA card, ask whether models run locally or remotely, "and then
  only install what is required", and their merge of the pull request that carries this
  ADR and builds it, which is their yes to it.
- **Date:** 2026-12-27
- **Builds on:** [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md),
  decisions 1 and 4 (code goes only where the person running toki has named);
  [ADR-0046](./0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md),
  whose consequences noted that a hosted-only install was not built.

## Context

torch and transformers, which run a local embedding model, were core dependencies since
the [stand-alone work](../records/2026/2026-12-05-toki-stand-alone.md): the user chose one
plain install command that gives a tool that can embed, over an optional extra. Every
install then took about 5.5 GB on Linux, most of it the CUDA libraries in torch's default
build, on a machine with no NVIDIA card and for a user of a hosted model alike. Measured on
2026-12-27 on Linux, the same install takes about 1.1 GB with torch's CPU-only build and
about 130 MB without torch and transformers. A plain `uv tool install` cannot ask a
question, and the user asked for an install that asks or checks and installs only what is
required. N5 bears on the default: no source code leaves the machine but to a service the
person running toki has named.

## Decision

1. **The local model's packages are optional.** torch and transformers are the extra
   `local`; `local-cpu` is the same with torch taken from PyTorch's CPU index, which
   `tool.uv.sources` names for torch alone, so every other package comes from PyPI. A
   runtime a local model needs goes in both extras. The hosted path imports none of them,
   and a test holds it to that.
2. **An install script, `install.sh`, settles what to install and runs one
   `uv tool install`.** It asks where the embedding model runs, and for a local model on
   Linux it looks for an NVIDIA card: with one, `local`; without one, `local-cpu`. For a
   hosted model it installs neither, and names `hosted`, an extra with no package, so that
   the choice is on record. It prints what it chose and the command.
3. **Options and variables answer where nobody can.** `--local` or `--remote`, `--gpu` or
   `--cpu`, and `TOKI_MODELS` and `TOKI_TORCH`; an option wins. The script asks only when
   its output is a terminal.
4. **With no answer, the default is local.** Nothing then leaves the machine (N5). A
   hosted model is installed for only when a person or a caller says so.
5. **An upgrade keeps the earlier answers.** Run again with no option, the script keeps
   what the installed toki was installed for: where the model runs, which torch build,
   whatever card it sees, and the tag, branch or commit it is pinned to. It reads that from the extra in uv's receipt of a finished
   install, so a toki with no extra has no answer to keep, and decision 4 holds for it. An
   option changes either.
6. **A checkout is not an install.** `uv sync` still brings the local model's packages,
   through the `models` dependency group that `dev` includes, so the tests and experiments
   run as before.

## Consequences

- The plain `uv tool install git+https://github.com/redazzo/toki` now gives a toki without
  the local model's packages. Under a shipped config its check fails open with a message
  that gives the script's command. This reverses the stand-alone record's choice.
- An install has two shapes of failure it did not have: a local config on a hosted-only
  install, which `toki status` reports with its fix, and a pip install of `local-cpu`,
  which gets torch's default build, since pip ignores `tool.uv.sources`.
- The lock holds both torch builds. Adding the CPU build moved the checkout's torch from
  2.15.0 to 2.16.0; an installed tool never read the lock, so it always took the newest
  torch its bounds allow.
- Rejected: keeping one plain command and documenting the CPU index as an opt-in (what the
  guide did for a day), which leaves every default install at 5.5 GB; having `toki setup`
  install packages into its own environment, which makes the tool change itself; and
  PyTorch's index named on the command line, which uv then prefers for every package that
  index mirrors.
- Run on Linux, without an NVIDIA card and with one. Not run: macOS
  ([backlog](../backlog.md#the-install-script-is-not-run-on-macos)).
