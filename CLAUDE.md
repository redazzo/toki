# CLAUDE.md

## How to work here

Every change to code, tests or docs runs as a session: use the
`yotamake:simple-session` skill. If the change is too big for one session (`simple-session`,
"Check the size"), use `yotamake:multi-session` instead. This holds when the user names the
branch, spells out the exact edit, or says it is quick and not to ask: the skill covers working
on a named branch, and its design check, checks, review, doc update and stop before commit
(at `Autonomy: pr`, before the merge) still apply.
Questions and explanations need no session.

**The one exception is a small change:** a few lines, easy to undo, and nothing that touches
security, data, a public interface or the checks, hooks and rules themselves. Claude may make it
without a session: it calls the `yotamake:without-harness` skill, says so in one line, and still
runs `scripts/check`. When unsure, or when the plugin is not loaded, it runs a session. The user can ask for
either one.

A session that changes code also runs the duplicate check, as the last thing before its report,
not beside its review; **Duplicate check (toki)** at the end of this file says how. Here, run
toki as `uv run toki …` from the repository root: this repository's `.toki/config.toml`
extends `v6`, which a toki installed from a release before it lacks (its `toki status`
names the problem). Leave the words of that section as `toki setup` writes them: a later
`toki setup` replaces it.

**If the plugin is not loaded** (no `yotamake:` skills are offered), its skills and hooks are
off. Follow these steps by hand:

1. Before an edit, cut a branch as **Branching and releases** says.
2. Follow **Architecture**, and update the doc that owns what you change.
3. Leave the files in `.claude/yotamake/protected-paths.conf` alone, if it exists.
4. Run `scripts/check` and fix what fails.
5. Stop and ask before commit, merge or push. The **Autonomy** line says when one yes already
   covers the commit and the push; a merge always needs its own.

If `git config core.hooksPath` prints nothing, run `git config core.hooksPath .githooks`, so
the pre-commit hook runs. To get the skills: `claude plugin marketplace add redazzo/Yotamake`,
then `claude plugin install yotamake@yotamake`.

## Project overview

toki (yotadiff until 2026-12-05, as records and experiment logs still call it;
[ADR-0039](./docs/decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decision 10) is a diff-driven
similar-function detector, a tool of its own that a harness or a single coding session runs
in any repository. It was first built for the Yotamake harness, and this repository is still
developed with that plugin (**How to work here**). After a coding agent writes code, it
maps the diff to functions and sub-blocks (tree-sitter), embeds them,
searches an index of the whole codebase for near-duplicates, optionally reranks with
Smith-Waterman alignment, and reports each pair over the cosine cut or proven a copy by hash
as a finding of facts: the proof or the cosine and its embedding model, and both sides'
places. The findings go back to the agent as text or JSON, and the agent decides each one
(reuse, extract or keep), and acts on it, before merge. An LLM judge classified each pair
into a verdict until
[ADR-0027](./docs/decisions/0027-findings-are-facts-and-the-caller-decides.md) removed it. The
spec is [docs/specifications/toki-diff-driven-similar-function-detection.md](./docs/specifications/toki-diff-driven-similar-function-detection.md).
Stack: Python 3.12+, managed with uv; ruff, mypy and pytest. The code lives in `src/toki/`
(see **Architecture**), tests in `tests/`, experiment runners and logs in `experiments/`.
Status: phase 0 (prototype and benchmark) is complete: all eight stages, the adapters,
`pipeline.py` and `cli.py` are built, experiments E1–E4
are logged, and `src/toki/configs/v1.toml` is the phase-1 configuration they chose (the
[phase 0 record](./docs/records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md)).
Next is the spec's phase 1, the report-only rollout. A first-use trial on one repository
through the one-command review (now `toki check`) ran ahead of it (the
[first-use record](./docs/records/2026/2026-11-25-first-use-with-yotamake.md)); open work is
in the backlog. Ahead of the spec's phase order, `toki sweep` reports a whole
repository's copies and near-copies, report-only
([ADR-0037](./docs/decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)). Hash
proof (equal statement-run hashes pair a copy whatever its cosine;
[ADR-0036](./docs/decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)) is built, off in
`Config`'s defaults and `src/toki/configs/v1.toml`; `src/toki/configs/v2.toml` (v1 plus hash proof) turns it on
and was the configuration the commands ran by default before v6 (the
[hash-proof record](./docs/records/2026/2026-12-03-hash-proof.md)). toki installs as a tool
from its git repository (the
[stand-alone record](./docs/records/2026/2026-12-05-toki-stand-alone.md)), through an
install script that takes only what the machine needs
([ADR-0047](./docs/decisions/0047-an-install-carries-only-what-its-machine-needs-chosen-by-an-install-script.md)). Its command line
is built for everyday use (the
[CLI redesign record](./docs/records/2026/2026-12-06-cli-redesign/README.md);
[ADR-0039](./docs/decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
[ADR-0040](./docs/decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md)): run inside a
repository, `toki setup` writes its `.toki/config.toml` and the section that makes its
coding sessions run `toki check`; `toki status` says what is set up; `toki check` checks
the work on a branch, committed or not, making the base index on demand; `toki answer` and `toki history`
record and count the answers to findings; `toki sweep` reports a whole commit; `toki index`
and `toki instructions` are the low-level commands. Every message
says what happened and the step to take, in a newcomer's words, and the commands share one
rule for options, exit codes and `--json` failures (the
[least-surprise record](./docs/records/2026/2026-12-20-toki-least-surprise/README.md)). toki parses TypeScript and Python, in
one repository or both together; `src/toki/configs/v3.toml` (v2 plus Python's exclude globs
and a judge prompt that names no language, a key now ignored) is not the default, and a source root may have
several segments (`src/toki`), so this repository splits into its packages as modules (the
[Python record](./docs/records/2026/2026-12-06-python-support.md)).
`src/toki/configs/v4.toml` (v3 plus the embedding instruction and its own cut; the
[instruction record](./docs/records/2026/2026-12-08-embedding-instruction-and-v4.md)) is not
the default either. `src/toki/configs/v5.toml` (v4 with build and migrations globs that no
longer drop a package named `build` or a framework's migration code;
[glob check](./experiments/logs/2026-12-10-phase1-v5-globs.md)) was what the guides gave Python
repositories. `src/toki/configs/v6.toml` (v5 without the judge's keys, cut 0.70;
[ADR-0035](./docs/decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), the
[v6 cut](./experiments/logs/2026-12-14-phase1-v6-cut.md)) is the default of `check`, `sweep`
and `setup`, and this repository runs toki on itself under it.
`src/toki/configs/v6-cpu.toml` (v6 with gte-modernbert-base, no instruction, cut 0.75; the
[CPU model cut](./experiments/logs/2026-12-27-phase1-cpu-model-cut.md) and its
[real changes](./experiments/logs/2026-12-28-phase1-cpu-model-real-changes.md)) is the default
in v6's place where toki is installed with torch's CPU-only build
([ADR-0048](./docs/decisions/0048-a-machine-with-no-gpu-runs-a-smaller-model-under-a-config-of-its-own.md)).
The calling agent decides each finding and acts on it without asking the user, and reports
what it changed or would change
([ADR-0044](./docs/decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).
toki computes no families of copies: the calling agent finds them in the findings and may
make one abstraction for a family, with evidence (ADR-0044, decision 2;
[ADR-0035](./docs/decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 7; the
[families record](./docs/records/2026/2026-12-13-families-as-facts.md) has the stage that
was built, measured and removed).

**Docs:** [docs/README.md](./docs/README.md) (index — start here; explains the four kinds of
doc and which doc owns what) · [docs/principles.md](./docs/principles.md) (the design
principles) · [README.md](./README.md) (setup) ·
[docs/guides/](./docs/README.md#guides) (install the tool, check a diff, change the config, run an
experiment, add an adapter) ·
[docs/decisions/](./docs/decisions/README.md) (ADRs — never edited, only superseded or amended) ·
[docs/records/](./docs/records/README.md) (history) · [docs/backlog.md](./docs/backlog.md)
(open work) · [site/](./site/index.md) (the public GitHub Pages site;
[docs/README.md](./docs/README.md#public-site)). A D-number (D5, D44, …) in code, configs or logs is a phase 0 decision:
[the decision list](./docs/records/2026/2026-11-21-phase-0-prototype-and-benchmark/decisions.md).

## Commands

```bash
uv sync                      # install dependencies into .venv (torch and transformers too: about 5 GB)
uv run pytest                # tests
uv run ruff check . && uv run ruff format --check .
uv run mypy src
```

## Checks

**`scripts/check` is the one gate.** Claude's skills, the pre-commit hook and CI all run it.
Add a check by editing that script, not by listing it here.

- `scripts/check` — full checks for what changed since the main branch, plus uncommitted
  work. Claude runs this before proposing a commit.
- `scripts/check --staged` — fast checks only, for what is staged. The pre-commit hook runs
  this. Slow checks sit behind `full` in the script and are left out.
- `scripts/check --all` — every check. CI runs this.

It prints one `PASS`/`FAIL` line per check. A person can skip the git hook once with
`git commit --no-verify`. Claude never does, even when asked: the user runs
that command.

**Test-first:** `no`. With `yes`, `simple-session` writes a failing test before a change in
behaviour.

## Branching and releases

- **Main branch:** `main`. Feature work happens on branches cut from it, never on it directly.
  A hook blocks edits while this branch is checked out. The one exception is a small change made
  without the harness (**How to work here**), where **Integration** allows it. Hooks read the name from
  `main-branch` in `.claude/yotamake/project.conf`; change both together.
- **Branch prefixes:** `feat/`, `fix/`, `refactor/`, `perf/`, `docs/`, `test/`, `chore/`.
- **Commits:** Conventional Commits, `type(scope): summary`.
- **Integration:** push and open a pull request against `main` on `origin`
  (`github.com/redazzo/toki`, public).
- **Autonomy:** `pr`: one approval, the user's yes to a plan or their request for a
  single-session change, covers that work's commits, the push of its branch and its pull
  request. The user merges, and a push to `main` still needs its own yes. With `ask` instead,
  Claude asks again before it commits, pushes or merges. `pr` works only
  where **Integration** says to open a pull request. `autonomy` in
  `.claude/yotamake/project.conf` copies this line; change both together, then run the harness
  installer again (`/yotamake:setup`), which adds or removes the `ask` rule for `git push`.
- **Pull request review:** `claude-fable-5-2, high`. With a full model ID and an effort here
  (`none` turns it off), a session that opens a pull request runs
  `.claude/yotamake/pr-review.sh` to review it with them, answers that review, and the user
  merges. The review is two model runs, each with a spend cap of $15 unless this line names
  another. `pr-review-model`, `pr-review-effort` and `pr-review-budget` in
  `.claude/yotamake/project.conf` copy this line; change both together, and see the comments
  there for how to write a cap. Each review costs money, and the script needs `gh` and
  `claude`, both signed in.
- **Evaluator:** `claude-fable-5-2, high`. With a full model ID and an effort here (`none`
  turns it off), `.claude/yotamake/evaluate.sh <spec>` has a fresh run try each
  acceptance criterion of a spec against the committed work, in a throwaway clone. A run has a
  spend cap of $5 unless this line names another, and a spec gets three runs on one branch.
  `evaluator-model`, `evaluator-effort` and `evaluator-budget` in
  `.claude/yotamake/project.conf` copy this line; change both together. Each run costs
  money and runs the project's code on this machine.
  Start it as `TMPDIR=/var/tmp .claude/yotamake/evaluate.sh <spec>` where `/tmp` is held in
  memory: its clone gets a `.venv` of about 5 GB, which on the disk of uv's cache takes almost
  no space.
- **Docs-only:** a branch that changes only files under `docs/` and Markdown files at the
  repository root other than `CLAUDE.md`.
- **Session size:** about 400 changed lines or 15 files in one diff, not counting lockfiles
  and generated files. `simple-session` sizes a change against it.
- **Worktree setup:** run `uv sync` in the new tree (`.venv/` is git-ignored).
  In a throwaway clone (the evaluator's), also run every toki command with `TOKI_HOME` set to
  the absolute path of `../toki-home`, a temporary folder beside the clone that is deleted
  with it: with the default home, each clone leaves an index behind in `~/.local/share/toki`.

## Conventions

**Trivial side-fix policy.** When you notice a bug, typo or inconsistency that is *not* part
of the current task, and the fix is trivial and side-effect-free (a doc or comment fix, an
obvious typo, a stale constant with no behavioural reach), fix it without asking, and note it
in the change summary or commit message. Anything non-trivial or with side effects
(behaviour, API, schema or migration changes, refactors, anything that could break callers)
must be raised and confirmed first. One exception: a change made for a toki finding needs no
confirmation
([ADR-0044](./docs/decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).
The stops in **Architecture** and the questions before commit, push and merge still hold for it.

**One owner per subject.** Every subject has one doc that owns it (the "Owns" table in
`docs/README.md`). A change in behaviour updates that doc in the same branch. Other docs link
to it rather than restate it. The public site (`site/`) is the one exception
([docs/README.md](./docs/README.md#public-site)).

**One-off operations are scripts, not endpoints.** A backfill, data migration or reindex with
no recurring caller is a script run locally, not a permanent endpoint. The test is "who calls
this next month?" An endpoint for a single use is permanent attack surface.

**Work too big for one session** runs as numbered sessions with a working folder that
survives `/clear`: git-ignored under `.scratchpad/`, or committed under `.sessions/` in an
ephemeral environment. See the `yotamake:multi-session` skill.

**Stop points are enforced.** `.claude/settings.json` puts `git merge`, `rebase`,
`reset --hard` and `tag` under `ask`, so Claude Code asks before each one. At
`Autonomy: pr` it has no such rule for `push`: a hook, `.claude/yotamake/push-guard.sh`, asks
about every push but a plain one of the approved branch, and about `gh pr merge`, so push in a
Bash call of its own. With `Autonomy: ask` the installer puts `push` under `ask` too.
`git commit` is
under `allow`: the skill asks the user first (at `Autonomy: pr` the one approval covers it), and the plugin's commit gate refuses a commit
until `scripts/check` and the review have run. Do not work around the `ask` rules or the guard with other
commands that have the same effect.

**Experiments are logged, append-only.** Every experiment (E1–E4 in the spec) records its
question, arms, dataset snapshot, full versioned config, metrics per arm, and the decision with
its reason, under `experiments/`. A log entry is never edited (but a link whose target moved is re-pointed, its text
unchanged: `experiments/README.md`); a production setting must trace back to the experiment
that chose it.

**Python style:** ruff's formatter and linter settle formatting and naming; type hints on
every public function, checked by mypy.

## Architecture

The design every change follows; the
[architecture reference](./docs/reference/architecture.md) holds the detail. Before writing code, look in **Shared code** for something
to reuse or extend. A change that would cross a **Boundary**, break a **Constraint** or a
listed requirement, go against an accepted ADR, or bring in a way of doing things that **Style** or **Patterns** does
not list stops before any edit and is raised with the user, whoever asked for it.

- **Style:** pipes and filters for the diff-check pipeline (spec stages 1–8, one filter
  each; stage 7, the judge, is removed: ADR-0035); hexagonal edges: every external service sits behind a port in `ports/` and is
  implemented in `adapters/`.
- **Modules:** all under `src/toki/`:
  `model/` the shared format between stages (Unit, Pair, Finding, Config,
  ModuleMap; dataclasses, pure); `stages/` one filter per stage (`map_units`, `prepare`, `embed`,
  `search`, `suppress`, `align`, `merge_emit`), plus the sweep's `group`,
  `deliberate` and `emit_groups` (ADR-0037); `ports/` Protocols (`Parser`,
  `Embedder`, `VectorIndex`, `Repo`, `Store`); `adapters/` their implementations
  (tree-sitter parsers for TypeScript and Python, served as one `Parser` by
  `multi_parser.py`, local Hugging Face embedders and any OpenAI-compatible embedding API (`openai_embedder.py`; it knows no service by name, ADR-0046), FAISS, git, sqlite
  store), plus six modules with no port: `tree_sitter_common.py` (the language-generic half of the tree-sitter parsers, TypeScript's
  and Python's: the walk, sub-block symbols, the token loop, units from byte offsets, char and
  line index, node counts), `files.py` (the CLI's config and output files, a repository's `.toki/config.toml` included, and whether the installed torch is the CPU-only build, which chooses between the two shipped defaults: ADR-0048, the section, the decision rules and the skills, and the files `toki setup` writes into a repository), `module_map.py` (stage 8's module map, read from the target
  repository through the `Repo` port; ADR-0038), `sweep_file.py` (the sweep's
  deliberate copies, `.toki/sweep.toml`, read the same way; ADR-0037),
  `toml_tables.py` (the TOML reading and checks those two share), and `home.py` (the home and its
  lock, and the I/O of the everyday commands: git calls, the main branch, the snapshot
  commit, the run folders; ADR-0043, decision 1);
  `configs/` the shipped config files
  (package data, read by `adapters/files.py`; `--config v6` names one);
  `instructions.md` the section a repository adds so that its coding sessions run
  `toki check` (package data; `toki instructions` prints it through `adapters/files.py`);
  `deciding.md` the decision rules, how to decide and record each finding, which `toki check`
  prints after its findings and `toki instructions --decide` alone (package data, read the
  same way; ADR-0042); `skill.md` and `toki_skill.md` the skills `toki setup` may write with `CLAUDE.md`:
  `toki-check`, which runs the check and follows the rules it prints, and `toki`, which names
  the command for any other request and holds the steps of a sweep (package data, read the
  same way; ADR-0045);
  `pipeline.py` the composition root (wires adapters, chains stages, enforces the time budget
  and fail-open; the sweep's chain, which judges nothing); `commands.py` the
  everyday commands' order of steps: `toki check` of the work on a branch or two commits (the
  order of its steps, the run it saves, what it found as a `CheckOutcome`), `toki
  history`, the counts of saved runs' answers (`History`), and `toki answer`, which writes
  one answer into the run that last showed the finding (`AnswerOutcome`), `toki status`,
  what a check or sweep would meet, each problem with its fix (`Status`), and `toki setup`,
  the repository's `.toki/config.toml`, instruction section and skills, each written after a yes
  (`SetupOutcome`);
  it calls `pipeline` functions for result objects and builds no adapter (ADR-0033, decision 5); `cli.py`
  the entry point (`check`, `status`, `setup`, `history`, `answer`, `index`, `sweep`, `instructions`): it prints each command's text or, with `--json`,
  one JSON document, and the progress the pipeline reports through the callback it passes
  in (ADR-0039, decision 4; ADR-0033, decision 6; stages never see it). Outside the package: `experiments/` (E1–E4
  runners and append-only logs; `claude_cli.py`, one blind `claude -p` call, for
  `llm.py`), `tests/`.
- **Boundaries:** a stage imports only `model/` and `ports/`, never another stage and never
  `adapters/`. `model/` imports nothing else in the package. `adapters/` import `ports/` and
  `model/`, never `stages/`. Only `pipeline.py`, `cli.py` and `commands.py` import
  `adapters/`, and `commands.py` builds no implementation of a port (ADR-0033, decision 5). (The
  import-linter contracts in `pyproject.toml` check these.) No network, model, database or
  file I/O outside `adapters/`, so source code can leave the environment only through an
  approved adapter (N5); a `forbidden` contract bars I/O and ML modules from `model/`,
  `ports/` and `stages/` (numpy and hashlib are allowed), and another bars `anthropic` from
  the whole package: it sends code to no model (ADR-0034, decision 2). These rules hold inside the
  package: `experiments/` is a second composition root outside it that may import any of it
  and do its own I/O, and nothing in `toki` imports `experiments` (ADR-0033, decision 5).
  The everyday commands make no network or model call of their own: `commands.py` and
  `adapters/home.py` reach a model only through `pipeline` (ADR-0034, decision 2), and the
  only model `pipeline` reaches is the embedder. In `experiments/`, only `llm.py` sends code
  to a model, and only from a target the person running it names, who answers for it
  (ADR-0034, decisions 6 and 7). No data built from a non-public repository
  (code, indexes, outputs, labels) is ever written inside this working tree, and logs and
  docs never quote it (ADR-0034, decisions 8 and 9).
  In `experiments/`, only `claude_cli.py` runs the `claude` CLI; nothing in the package does
  (ADR-0034, decisions 2 and 6). The package sends code off the machine only through an embedder
  that does so: only the hosted embedder adapter calls an embedding API, and only the
  service a config names, from any target whose config names it, which `toki status` and
  every run that sends code name (ADR-0046, decision 1; ADR-0034, decision 4); with a local
  embedder nothing leaves (N5).
- **Shared code:** `model/` for the types passed between stages, and beside them the pure
  helpers several stages need: line ranges (`model/ranges.py`), the normalised-code
  fingerprint and the token hashes behind a proof (`code_fingerprint`, `abstract_tokens`,
  `tokens_fingerprint`, `raw_fingerprint` in `model/fingerprint.py`), the F14 module fallback (`module_of`) and the module map, with whether modules may import a module (`ModuleMap.importable`; `model/modules.py`), a unit's statement runs with their tokens (`statement_runs`), a unit's tokens
  in a span (`tokens_in`, `within`), a unit's function and size (`function_of`, `named_nodes`), a sub-block's symbol and whether it is a callback's body (`block_symbol`, `block_kind`, `is_callback`), the names a unit calls (`callees`), the units that have a
  vector (`with_vectors`), roots
  at any depth (`under_root` in `model/paths.py`), location ids (`location_id`, `finding_id`), a unit's place (`place_of`), where it is in the base commit (`Unit.base_place`, mapped by `FileDiff.base_lines`) and a base place in the checked tree (`ToHead`),
  the vector transform
  (`apply_transform` in `model/records.py`), the sweep's groups and connected components (`components` in `model/sweep.py`), and whether a saved run showed a finding (`is_shown` in `model/findings.py`: every one since ADR-0027, all but `not_similar` before), and how any error becomes a person's text (`reason_of`, `words_of` for a library's error and `first_sentence` for one that puts its advice on the same line, and for an `OSError` `os_reason`, `os_words` and `os_step`, with the steps several adapters share, in `model/errors.py`), with the kind of fix a `TokiError` names in `fix` (`WAIT`, `REBUILD`, `MORE_TIME`), which `commands.py` words from the steps the command that runs can offer (`said`, `rebuild_command`, `more_time`), and a number with its noun (`count` in `model/words.py`). Port fakes
  for tests in `tests/fakes/`. The
  [pipeline reference](./docs/reference/diff-check-pipeline.md) lists them.
- **Patterns:** errors: stages raise typed errors; `pipeline.py` catches them, logs, and lets
  the caller's review stage proceed (fail open, N6). Every error a person sees is one
  `TokiError` family (`StepError` included): the raiser says what happened and the step,
  `reason_of` gives the text, `commands.py` adds a step only it knows, and `cli._run` catches
  once for every command (an `OSError` too; Ctrl-C in `cli.main`, exit 130), so no command
  prints a traceback; `tests/test_messages.py` holds each message to the rules. Config: one versioned `Config` object (N4), under the shipped default the installed torch build chooses when nothing names a config (ADR-0048, decision 2), built
  by `cli.py` and passed in; stages never read the environment. A config `cli.py` cannot
  build fails `toki check` open, as the check reports (ADR-0039, decision 6). Logging: structured JSON
  outcome events through the `Store` port (F12). Data access: only through ports.
- **Constraints:** Python 3.12 or later. No source code leaves the machine except to a
  service the person running toki has named, and toki says where (N5; ADR-0034). The diff check stays within
  the time budget of the caller's review stage (N2), which starts once its base index is
  found or built (ADR-0040, decision 9), and fails open (N6). Precision before recall (N1).
- **Domain language:** the terms (unit, sub-block, finding, proven copy, who decides,
  suppression list, round, caller, review stage) are defined in the
  [spec](./docs/specifications/toki-diff-driven-similar-function-detection.md).
- **Decisions:** accepted ADRs in [docs/decisions/](./docs/decisions/README.md) are part of
  the design. A change that needs a different one gets a new ADR first. What must stay true
  whatever the design is: the N and F requirements in the
  [spec](./docs/specifications/toki-diff-driven-similar-function-detection.md); only the user's
  yes changes one.

## Duplicate check (toki)

toki looks in a session's work for code that copies or re-writes code already in the
repository. It reports only: it changes nothing here, and nothing waits on it.

On every branch that changes code (more than comments), once the code is what you mean to
commit and before you propose the commit, start `toki check` from the repository root in the
background and go on with the rest of your review. It compares your work with the main
branch, which its `compared with` line names: if that is the wrong branch, run it again with
`--main <branch>`. It takes a few minutes when it must first make an index of the commit your
work is compared with, and less than a minute once that index is made. It exits 0, or 2 when
its command line or its home (where it keeps indexes and saved runs) is wrong. If `toki` is
not installed, or exits 2, or prints a line that starts `toki check: failed` or
`toki check: not checked`, say so in your report and go on. You may report before it
finishes: say that it is still running, and report its findings when it ends. If a later fix
adds a new function, run it again. Never commit, or treat the branch as blocked or cleared,
because of it.

When it prints findings, it prints after them how to decide and record each one: follow
those rules. If it prints findings and no rules, run `toki instructions --decide`; if that
fails, the installed toki is older than this section: say so. What to do about each finding,
a code change included, is your decision; the user need not review them. Report what you
changed because of a finding, what you would change, and how many you kept, or "none".
