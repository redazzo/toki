---
kind: record
date: 2026-12-06
status: current
---

# toki's command line redesigned for everyday use

**Date:** 2026-12-06 · **Status:** open: 16 sessions (S1 to S11b), run under autopilot,
and two sessions of review fixes, on `feat/cli-redesign`, in pull request
[#51](https://github.com/redazzo/toki/pull/51); merged into `main` on 2026-12-06 as
`f7e55d6` and tagged `v0.2.0`.
**Design:** [ADR-0021](../../../decisions/0021-command-line-for-everyday-use.md) (the command
line, the home, output, exit codes, the repository's config, `setup`) and
[ADR-0022](../../../decisions/0022-index-builds-on-demand-under-a-lock.md) (index builds on
demand under a lock, the build key, one store schema). **Before it:**
[toki made a tool of its own](../2026-12-05-toki-stand-alone.md).

Once toki could be installed in any repository, its command line was the next thing in the
way: someone new had to learn its storage layout, its build keys and its internal terms
before a command worked, and got JSON and jargon back. The user asked for a git-style
command line for people new to it: commands that work from inside a repository with no
options, readable output by default, and messages that say what happened and what to run
next. No backward compatibility was needed, since toki is new.

How it works now: the [pipeline reference](../../../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy)
(commands, output, progress, messages, exit codes, the home and the lock), the
[configuration reference](../../../reference/configuration.md#the-repositorys-own-config) (the
repository's own config) and the
[architecture reference](../../../reference/architecture.md) (layers and persisted state). The
steps are in the [install guide](../../../guides/installing-toki.md), the
[checking guide](../../../guides/checking-a-diff.md), the
[sweep guide](../../../guides/running-a-sweep.md) and the
[upgrade guide](../../../guides/upgrading-toki.md). This record holds what was built, in what
order, and what was decided on the way.

## What was built

The everyday commands are `toki setup`, `status`, `check`, `answer`, `history` and `sweep`;
the low-level ones are `toki index` and `toki instructions`. `toki review` and its
`--tally` are gone; a hidden `review` says what replaced them and exits 2.

| Session | Commit | What |
|---|---|---|
| S1 | `ef19d7c` | ADR-0021 and ADR-0022, superseding ADR-0019, ADR-0009 and ADR-0013; ADR-0014 and ADR-0015 stand as written. |
| S2a | `d894697` | The store has one schema, made by one CREATE script; a store of any other version is refused, left as it was, with a message naming its path, what deleting it loses and the `rm -f` command. The always-empty `builds.windows` column went. |
| S2b | `fb6907a` | Builds and fitted transforms are keyed by commit plus `BuildKey`: config version, the embedder's identity (model, revision, dtype, device) and an index format number. Pruning drops builds of another format. `pipeline.embedder_identity` finds a build without loading the model. Store schema 7. |
| S3a | `9779f4c` | `adapters/review_home.py` became `adapters/home.py`. The home is `--home`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`, refused inside the repository checked or inside toki's own checkout. The lock gained a shared mode, a non-waiting try, and per-key build locks. Two first opens of one new store no longer race. |
| S3b | `a5e2035` | `check` and `sweep` build their commit's index on demand: the data directory's lock shared while a build is used, the key's lock exclusive to make one, pruning only when no other run holds the lock. The check's time budget starts after its base build. Nothing to index became an outcome, not a failure. |
| S4a | `edab43b` | `toki check` replaced `toki review`: `review.py` became `commands.py`, which calls `pipeline.run_check` and reads its result, with no captured output and no temporary findings file. Import layers `cli > commands > pipeline > adapters`. |
| S4b | `7a4e652` | `toki history` replaced `toki review --tally`; run folders it cannot read are skipped and counted in one line. |
| S4c | `8a4450a` | Global options `-C`, `--home`, `--config`, `--main`, `--wait`, `--json`, before or after the command. `index` and `sweep` lost `--data` and the repository argument; `--rev` defaults to `HEAD`; `index --rebuild` replaced `--if-missing`. The main branch is found from `origin/HEAD`, else `main` or `master`. Exit codes 0, 1 and 2 for every command, with `check` exiting 0 after any valid command line. `toki` alone prints a start guide; every `--help` ends with examples and exit codes. |
| S5 | `8cceb6c` | A repository's own `.toki/config.toml`, found without `--config`, with `extends` naming a shipped config; without a version of its own it may set only `source_roots`, `judge_backend`, `time_budget_s` and `sweep_judge_budget`. Its overrides are recorded in `run.json`, the findings document and the sweep report, and `history` groups runs by version and overrides. Config errors name the file, the key and what is accepted. |
| S6 | `ecc81b4` | Every command prints text by default, outcome first, built in `cli.py` from result objects, and one JSON document with `--json`, with `status` in each. Colour on a terminal unless `NO_COLOR`. A progress callback from `cli.py` through `commands.py` into the pipeline (model load, parse, embed, judge): one redrawn stderr line on a terminal, and one plain line wherever a new build starts. |
| S7 | `c6eb9ae` | Every message a person sees rewritten: what happened, what it means, the fix, with no stage names, requirement numbers or error classes. Adapter errors (API key, `claude` command, API status, git, lock, store, model) carry their fix. The sweep report gained `judge_error`. |
| S8 | `44f1413` | `toki answer` records the coding agent's or the user's answer to a finding, in the run that last showed it or a named one; `instructions.md` rewritten around `toki check` and `toki answer`. |
| S9 | `16c4c42` | `toki status` reports the repository, main branch, config and its source, home, index builds and a refused store, the judge and that it sends code to Anthropic, the embedding weights, and `source_roots` against the code, each problem with its fix, with no network or model call. |
| S10 | `4f46ca3` | `toki setup` finds the main branch and source folders and writes `.toki/config.toml` and the toki section of `CLAUDE.md` or `AGENTS.md` (replacing one already there), each only after a yes or `--yes`; it never commits, and ends with the status checks. |
| S11a | `c07cd3e` | The guides rewritten for the new commands. |
| S11b | `80dc53a` | Root `README.md`, CLAUDE.md, the definition of done, the backlog, this record; three help and stub texts corrected. |
| Review | `c5528a1` | ADR-0023: `toki setup --main` saves the main branch in `.toki/config.toml`, under `[repository]`. |
| Review A | `d1a98d6` | The pull request's review, first half: answers given side by side all kept, `setup` writing through a symlinked instructions file, paths kept whole in `status`, the saved main branch read. |
| Review B | `2b102e4` | Its second half: `sweep` says when old indexes were not deleted; no run folder is left without its `run.json`; a bad config in `check` names the fix; `check --commits` records no branch and refuses `--main`; a local main branch left behind gives way to `origin`'s; `--json` covers `toki` alone and a refused command line; this record's two working files restored beside it. |
| Release | `40fadef`, `4194ef8` | The version bumped to 0.2.0; two main-branch tests made to commit in a clone without a git identity, which CI lacks. |

Tests: `tests/test_check.py` (`check` over a fixture repository with real git, FAISS and
SQLite and a fake embedder and judge; the hidden `review`), `test_history.py`,
`test_answer.py`, `test_status.py`, `test_setup.py`, `test_repo_config.py`,
`test_home.py` (home resolution and the lock), `test_store.py` (schema refusal),
`test_pipeline.py` and `test_sweep_pipeline.py` (on-demand builds, two first builds build
once, a sweep reuses a check's build), `test_cli.py` (global options, exit codes, start
guide, `--json`, progress under a fake terminal) and `test_messages.py`, which raises each
failure a person can meet and holds it to ending with its fix. Each acceptance criterion
and how it was met, as of S11b, is in [report-criteria.md](./report-criteria.md), kept from
the effort's working folder.

Hand checks, on throwaway repositories of made-up code: the first `toki check` with no
options built the base index and printed a finding in about 11 s with the model cached
(S4a); progress redrawn in place on a pseudo-terminal, nothing extra with `--json` or piped
but the build line (S6); `toki setup` with no terminal, with `--yes` twice, and on a
pseudo-terminal (S10).

## Decisions taken along the way

The user decided four things at the start: no backward compatibility, a `toki answer`
command, `toki setup` in this effort, and the working folder committed for review. During
the run the user also decided:

- **S2 split into S2a and S2b** (D17), since the build key alone touched about 25 files.
- **A refused home exits 2 even when it came from `TOKI_HOME`** (D18), so a misconfigured
  environment stops hooks and CI steps until it is fixed.
- **S6 kept as one commit** at about 1,000 changed lines (D19).
- **Commit each session locally, push once the user is back** (D16).

Under autopilot, these were taken as recommended and marked `assumed`; ADR-0021 and
ADR-0022 hold them, and the user accepted both with the plan:

- **Exit codes** (D1): 0 done, 1 failed, 2 bad command line or config, for every command;
  `check` exits 0 after any valid command line, since it only reports and a hook or CI step
  cannot read instructions.
- **Repository config overrides** (D2): without its own version, a repository config may set
  only keys that cannot make a stored index, transform or cached verdict wrong; the four
  keys were fixed in S5 after tracing each through the stages and caches.
- **The store refuses an old schema rather than upgrading or deleting it** (D3): the verdict
  cache cost judge calls, so deleting is the user's step.
- **The build key adds the embedder's identity and a format number, not toki's version**
  (D4): a toki version in the key would rebuild on every upgrade. A GPU build is not reused
  on a CPU.
- **Module names** (D5): `commands.py` and `adapters/home.py`.
- **No migration of old run folders or data** (D6): `history` skips what it cannot read.
- **What `setup` writes** (D7): `.toki/config.toml` and a section in `CLAUDE.md` or
  `AGENTS.md`, each after a yes or `--yes`, never twice, never committed.
- **Answer forms** (D8): `toki answer ID right|wrong …` for the user, `--agent --decision
  --evidence` for the coding agent.
- **Text unless `--json`, even off a terminal** (D9): a coding session captures stdout and
  needs the text; one plain line when a first build starts, since sessions have command
  timeouts.
- **Home location and refusal** (D10), and **no `--data` anywhere** (D11).
- **Two ADRs that supersede, no amendments** (D12): ADR-0009, 0014 and 0015 already had two
  amendments each.
- **What the lock covers** (D13): shared to use a build, exclusive to make one, prune only
  when alone, so checks run side by side and a sweep does not block them.
- **A hidden `review` stub** (D14) for repositories whose pasted instructions still name it.

At the pull request's review, the user decided:

- **Keep the hidden `toki review` stub** (D14), as built.
- **Save the main branch** that `toki setup --main` names, so later commands find it
  ([ADR-0023](../../../decisions/0023-setup-saves-the-main-branch.md), amending ADR-0021's
  decisions 4 and 9).
- **Tag the redesign `v0.2.0`** once the review is addressed, at its merge.

Choices made inside sessions:

- **`toki index --rebuild`** replaced plain `index` always rebuilding; reuse is the default
  (S1).
- **Two lock protocols stay** (S3b): the commands prune under the data directory's lock;
  the FAISS adapter keeps its own, since `experiments/` and tests call `build_index` without
  the directory lock.
- **A store write waits up to 30 s for another** (S3a), checked against the time budget in
  S3b: the budget is checked only between steps, and 30 s is small beside v2's 1800 s.
- **A file without `extends` may not take a shipped config's version unless it equals that
  config** (S5), found by the design read: otherwise it could reuse that version's builds and
  verdicts with other values.
- **`TokiError.reason`** holds the message without the part's name, so people see no class
  names while `str(error)` stays as experiments match it (S7).

## Changes from the plan

- S2 was split (D17), making 16 sessions after S0.
- S4a, S4c, S6 and S7 passed the session size line (about 1,140, 775, 1,000 and 800
  changed lines); each was kept whole because it could not ship in halves (S6 by the
  user's choice, D19).
- The review found and fixed defects the plan did not foresee: Hugging Face download bars
  shown off a terminal, `sweep --out` that could not write reporting `ok` (S6); `answer` and
  `history` reading `answers.json` differently (S8); a blank answer in `setup` writing a
  file without a yes, and a refused `--home` writing into the repository before exiting
  (S10); a traceback from `history` on an unreadable runs folder (S4b).
- A9's second half, the user's review of the rewritten messages, has not happened: the
  list is [messages.md](./messages.md), kept from the effort's working folder as of S7.
- The pull request's review asked for the fixes in the two review sessions above, all of
  them, the optional points included, by the user's choice.

## What is left

- The user's review of the message list (A9): done in the
  [least-surprise effort](../2026-12-20-toki-least-surprise/README.md), reviewed on
  2026-12-21 and signed off on 2026-12-22. Until toki has been used on real work, the
  definition of done's "someone new to toki can use it" stays unticked.
- Upgrade the trial repository's tool and replace its instructions with `toki setup`, then
  its first run on real work —
  [backlog entry](../../../backlog.md#run-the-installed-toki-check-end-to-end-in-the-trial-repository)
- Experiments prune without the repository lock —
  [backlog entry](../../../backlog.md#experiments-prune-index-builds-without-the-repository-lock)
- `toki sweep` and a reused `toki index` import torch to find the device —
  [backlog entry](../../../backlog.md#toki-sweep-and-a-reused-toki-index-import-torch-to-find-the-device)
- `check --commits` reads the config from the working tree; `status` and `setup` items are
  prose in `--json`; a wrong `-C` exits 1; adapter messages name options to experiment
  callers — [backlog entry](../../../backlog.md#small-gaps-left-by-the-command-line-redesign)
- The instruction text carries no version —
  [backlog entry](../../../backlog.md#the-section-and-skill-a-repository-holds-carry-no-version)
