# CLAUDE.md

## How to work here

Every change to code, tests or docs runs as a session, however small: use the
`yotamake:simple-session` skill. If the change is too big for one session (`simple-session`,
"Check the size"), use `yotamake:multi-session` instead. This holds when the user names the
branch, spells out the exact edit, or says it is quick and not to ask: the skill covers working
on a named branch, and its design check, checks, review, doc update and stop before commit
still apply.
Questions and explanations need no session.

A session that changes code also runs the duplicate check, beside its review and before it
proposes the commit, as **Duplicate check (toki)** at the end of this file says. Here, run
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
5. Stop and ask before commit, merge or push.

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
(reuse, extract or keep) before merge. An LLM judge classified each pair into a verdict until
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
[stand-alone record](./docs/records/2026/2026-12-05-toki-stand-alone.md)). Its command line
is built for everyday use (the
[CLI redesign record](./docs/records/2026/2026-12-06-cli-redesign/README.md);
[ADR-0039](./docs/decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
[ADR-0040](./docs/decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md)): run inside a
repository, `toki setup` writes its `.toki/config.toml` and the section that makes its
coding sessions run `toki check`; `toki status` says what is set up; `toki check` checks
uncommitted work, building the base index on demand; `toki answer` and `toki history`
record and count the answers to findings; `toki sweep` reports a whole commit; `toki index`
and `toki instructions` are the low-level commands. toki parses TypeScript and Python, in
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
toki computes no families of copies: the calling agent finds them in the findings and may
propose one abstraction for a family, with evidence and the user's yes
([ADR-0035](./docs/decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decisions 5 and 7; the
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
`git commit --no-verify`. Claude never does unless the user asks.

**Test-first:** `no`. With `yes`, `simple-session` writes a failing test before a change in
behaviour.

## Branching and releases

- **Main branch:** `main`. Feature work happens on branches cut from it, never on it directly.
  A hook blocks edits while this branch is checked out. Hooks read the name from
  `main-branch` in `.claude/yotamake/project.conf`; change both together.
- **Branch prefixes:** `feat/`, `fix/`, `refactor/`, `perf/`, `docs/`, `test/`, `chore/`.
- **Commits:** Conventional Commits, `type(scope): summary`.
- **Integration:** push and open a pull request against `main` on `origin`
  (`github.com/redazzo/toki`, public).
- **Docs-only:** a branch that changes only files under `docs/` and Markdown files at the
  repository root other than `CLAUDE.md`.
- **Session size:** about 400 changed lines or 15 files in one diff, not counting lockfiles
  and generated files. `simple-session` sizes a change against it.
- **Worktree setup:** run `uv sync` in the new tree (`.venv/` is git-ignored).

## Conventions

**Trivial side-fix policy.** When you notice a bug, typo or inconsistency that is *not* part
of the current task, and the fix is trivial and side-effect-free (a doc or comment fix, an
obvious typo, a stale constant with no behavioural reach), fix it without asking, and note it
in the change summary or commit message. Anything non-trivial or with side effects
(behaviour, API, schema or migration changes, refactors, anything that could break callers)
must be raised and confirmed first.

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
`reset --hard` and `tag` under `ask`, so Claude Code asks before each one. `git commit` and
`git push` are under `allow`: the skill asks the user first, and the plugin's commit gate
refuses a commit until `scripts/check` and the review have run. Do not work around the `ask` rules with other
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
to reuse or extend. A change that would cross a **Boundary**, break a **Constraint**, go
against an accepted ADR, or bring in a way of doing things that **Style** or **Patterns** does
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
  `multi_parser.py`, local Hugging Face embedders and any OpenAI-compatible embedding API (`openai_embedder.py`, Voyage among them), FAISS, git, sqlite
  store), plus six modules with no port: `tree_sitter_common.py` (the language-generic half of the tree-sitter parsers, TypeScript's
  and Python's: the walk, sub-block symbols, the token loop, units from byte offsets, char and
  line index, node counts), `files.py` (the CLI's config and output files, a repository's `.toki/config.toml` included, the instruction text, and the files `toki setup` writes into a repository), `module_map.py` (stage 8's module map, read from the target
  repository through the `Repo` port; ADR-0038), `sweep_file.py` (the sweep's
  deliberate copies, `.toki/sweep.toml`, read the same way; ADR-0037),
  `toml_tables.py` (the TOML checks those two share), and `home.py` (the home and its
  lock, and the I/O of the everyday commands: git calls, the main branch, the snapshot
  commit, the run folders; ADR-0039, decision 2);
  `configs/` the shipped config files
  (package data, read by `adapters/files.py`; `--config v6` names one);
  `instructions.md` the instruction a repository adds so that its coding sessions run
  `toki check` (package data; `toki instructions` prints it through `adapters/files.py`);
  `pipeline.py` the composition root (wires adapters, chains stages, enforces the time budget
  and fail-open; the sweep's chain, which judges nothing); `commands.py` the
  everyday commands' order of steps: `toki check` of uncommitted work or two commits (the
  order of its steps, the run it saves, what it found as a `CheckOutcome`), `toki
  history`, the counts of saved runs' answers (`History`), and `toki answer`, which writes
  one answer into the run that last showed the finding (`AnswerOutcome`), `toki status`,
  what a check or sweep would meet, each problem with its fix (`Status`), and `toki setup`,
  the repository's `.toki/config.toml` and instruction section, each written after a yes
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
  Only `experiments/claude_cli.py` runs the `claude` CLI; nothing in the package does
  (ADR-0034, decisions 2 and 6). The package sends code off the machine only through an embedder
  that does so: only the hosted embedder adapter calls an embedding API, and only the
  service a config names, from any target whose config names it, which `toki status` and
  every run that sends code name (ADR-0034, decisions 3 and 4); with a local
  embedder nothing leaves (N5).
- **Shared code:** `model/` for the types passed between stages, and beside them the pure
  helpers several stages need: line ranges (`model/ranges.py`), the normalised-code
  fingerprint and the token hashes behind a proof (`code_fingerprint`, `abstract_tokens`,
  `tokens_fingerprint`, `raw_fingerprint` in `model/fingerprint.py`), the F14 module fallback (`module_of`) and the module map, with whether modules may import a module (`ModuleMap.importable`; `model/modules.py`), a unit's statement runs with their tokens (`statement_runs`), a unit's tokens
  in a span (`tokens_in`, `within`), a unit's function and size (`function_of`, `named_nodes`), a sub-block's symbol and whether it is a callback's body (`block_symbol`, `block_kind`, `is_callback`), the names a unit calls (`callees`), the units that have a
  vector (`with_vectors`), roots
  at any depth (`under_root` in `model/paths.py`), location ids (`location_id`, `finding_id`), a unit's place (`place_of`), where it is in the base commit (`Unit.base_place`, mapped by `FileDiff.base_lines`) and a base place in the checked tree (`ToHead`),
  the vector transform
  (`apply_transform` in `model/records.py`), the sweep's groups and connected components (`components` in `model/sweep.py`), and whether a saved run showed a finding (`is_shown` in `model/findings.py`: every one since ADR-0027, all but `not_similar` before). Port fakes
  for tests in `tests/fakes/`. The
  [pipeline reference](./docs/reference/diff-check-pipeline.md) lists them.
- **Patterns:** errors: stages raise typed errors; `pipeline.py` catches them, logs, and lets
  the caller's review stage proceed (fail open, N6). Config: one versioned `Config` object (N4) built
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
  the design. A change that needs a different one gets a new ADR first.

## Duplicate check (toki)

toki looks in a session's work for code that copies or re-writes code already in the
repository. It reports only: it changes nothing here, and nothing waits on it. Two commands
do the work: `toki check` finds the copies, and `toki answer` records what was decided about
each one.

**Check.** On every branch that changes code (more than comments), once the code is what you
mean to commit and before you propose the commit, start this from the repository root in the
background and go on with the rest of your review:

```bash
toki check
```

It checks committed, uncommitted and untracked work against the main branch, which it finds
from `origin/HEAD`, else `main` or `master`; if that is not this repository's main branch,
add `--main <branch>`. It takes a few minutes, longer the first time, when it builds the main
branch's index, and always exits 0 except on a bad command line. If `toki` is not installed,
or its first line says `failed` or `not checked`, say so in your report and go on. You may
report before it finishes: say that it is still running, and report its findings when it
ends. If a later fix adds a new function, run it again under the same rule. Never commit, or
treat the branch as blocked or cleared, because of it.

**Decide each finding it prints.** Its second line, `compared with`, names the commit your
work was compared with and the config. Each finding starts with its id (`f-` and 16 hex
digits) and how toki found the pair: `proof`, or `cosine <score> (<model>)`, how alike that
embedding model finds the two pieces (at most 1). `new:` and `match:` name each side's file,
lines and function, and a `lines:` line, when there is one, the part that matched. toki
judges nothing: a cosine says that two pieces look alike, not that one copies the other, and
most cosine findings are not copies. A `proof:` line is a fact: equal hashes of the
normalised code prove that the run it names was copied, verbatim or with names or literals
changed, not that sharing is right, so the rules below still decide. A `company:` line counts
other code that matches what the pair shares: the functions that share a proven run (the
match among them), or other code near the new one; a large company says the pair is one of a
family, but the rules below still judge the pair alone. Every line number printed is from
the tree when the run started. `(base 43-60)` after a `new:` or `match:` line, with the
file's old path if it was renamed, says where that piece is in the commit on the `compared
with` line; with nothing after it, its lines there are the same. `(all lines new)` means that
commit does not have the piece there: it is new, or was moved or wholly re-written.

Look at the repository and choose `reuse` (call the existing code), `extract` (move one
implementation somewhere both can use) or `keep` (keep both). Keep both is the default.

Before you choose, answer two questions about the pair, with evidence. Do the two pieces do
the same job, not just look alike? Has one side ever been changed without the other, or
written without something the other already had? Run `git log -L <start>,<end>:<file> <base>`
on each side, where `<base>` is the commit on the `compared with` line: use the side's `base`
lines (and path) where it shows them, else its printed lines, and skip a side marked
`(all lines new)`. A name after the `base` lines, as in `(base 1-7 alpha)`, is the function
there in that commit: the piece was renamed, or replaced that code; say which. Then look at
what this branch changes on each side. A change made to one side that the other needed too, then or later, is
the failure that (1) below asks you to name, already seen: it meets (1), and common code that
has drifted this way is not boilerplate. A history that starts at a commit adding the whole
range (a moved file, or a shallow clone: `git rev-parse --is-shallow-repository` prints
`true`) shows nothing either way: say that the question is not verified, not that the code
never drifted.

- Recommend reuse or extract only when both hold, with evidence (file and line), for the
  two pieces or, as below, for a part of each: (1) the two pieces implement the same rule or
  behaviour, so that changing one and forgetting the other would make the program wrong or
  inconsistent; name that failure; and (2) both sides can import the shared code, and you
  say what would change. Saving lines, tidiness, or having many small copies is not enough.
- Keep both otherwise, with evidence (file and line): what differs (other than a change one
  side got and the other needed), what is already shared, that the common part is
  boilerplate that has never drifted (a guard, an error check, a request wrapper, a handler
  skeleton), or what stops sharing. "They are separate parts" is not enough.
- Decide each finding on its pair. When the two pieces do different jobs but a part of each
  (a step, a loop, a run of statements) does the same one, you may recommend extracting that
  part, when (1) and (2) hold for the part: name the failure that changing it on one side and
  not the other would cause, and say where both sides would import it from and what would
  change. Record it as `extract`, with the part's lines on both sides in your evidence. A
  common part that is boilerplate, as above, stays. Other copies are for **Families** below.
- A comment in the code is a claim to check, not evidence.
- Say what you could not verify.

**Families.** Several findings, or a large `company:`, can point at one family of copies:
one function written once per framework, per client (sync and async), or per adapter. toki
does not list families; when the findings show you one, look for its other members in the
repository. After you have decided each finding, you may propose one abstraction for the
family, but only when both hold, with evidence (file and line), as for a pair: (1) changing
one member and forgetting another would make the program wrong or inconsistent; name that
failure; and (2) every member can import the shared code. List the members, and say from
`git log -L` on each whether one was changed without the others, then or later. In a large
family you may read only some members: say which you did not read. Members that do one job
in different ways (another router, an adapter with its own algorithm) are siblings, not
copies: leave them out. Keeping the copies is the default. Put the proposal in your report
and ask; make no change for a family in this session unless the user says so.

Record your decision for each finding as soon as you make it:

```bash
toki answer <finding> --agent --decision reuse|extract|keep --evidence "<file:line, and why>"
```

**Report, ask, and record the user's answer.** List every finding in your report with your
decision and its evidence, or "none", and ask the user whether each is right: it names code
that really is a copy or a re-write, whether or not it is worth changing. Change nothing
because of a finding without the user's yes. Record only what the user said, in their words:

```bash
toki answer <finding> right|wrong [--changed|--no-change] [--decision reuse|extract|keep] [--note "<their words>"]
```

`right` or `wrong` is their answer to whether it is a real copy; `--changed` or
`--no-change` their yes or no to a change it led to; `--decision` and `--note` only if they
gave them; add `--planted` only if they say the copy was a test. Leave out what they have not
answered. `toki answer` writes into the latest run that showed the finding, so run it even
after a fix made the finding go away; it accepts the start of an id when no other finding's
id starts so. `toki history` counts the answers. Runs quote this repository's code and are
saved outside it: never copy a run, or text from one, into a repository.
