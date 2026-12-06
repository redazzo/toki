---
kind: record
date: 2026-12-06
status: historical
---

# Messages rewritten in S7 (A9's list, for the user's review)

Kept as written at S7, from the effort's working folder, for the user's review (A9); the
[record](./README.md) says what came after. `tests/test_messages.py` holds the messages as
they now read.

Written under autopilot for the effort's final report (plan S7, step 2). Each row: where
the message is raised, its old text, its new text. `<…>` stands for a value. Failures each
end with the step that fixes them; `tests/test_messages.py` raises each failure marked (T)
and holds it to that, and checks the start guide, `review` stub, exit-code lines and every
`--help` for internal terms.

## How a failed check reads

`toki check` exits 0 whatever happens after a valid command line. Its failure text changed
shape, for every cause:

- Old: `toki check: failed open at <stage>: <ErrorClass>: <adapter>: <message>`
- New, three or four lines:
  `toki check: failed while <what it was doing>, so your work was not checked`
  `  <reason, which ends with the fix>`
  (`  The index it uses may be missing or damaged; rebuild it with toki index … --rebuild`)
  `  The check only reports, so carry on with your work.`

What it was doing (`cli._DOING`, by the step): reading the config; reading the repository;
starting up; finding or building the index of the commit your work is compared with;
waiting for another toki run; loading the index of the commit your work is compared with;
reading the repository's modules; finding the functions your work changed; preparing the
changed code; embedding the changed code; searching for similar code; setting aside pairs
already answered; lining up the similar code; asking the judge; writing the findings.

The reason is the error's message without the class and the part's name (`TokiError.reason`,
`model.reason_of`). The findings document's and the store's `failure.message` carry the same
reason; `failure.stage` and `error_type` stay. A failure that is no toki error (a bug) reads
`a bug in toki stopped it (<ErrorClass>: <message>); please report it`.

## Errors from adapters

| Where | Old | New |
|---|---|---|
| `adapters/anthropic_key.py` `api_key` (T) | `ANTHROPIC_API_KEY is not set (nor CLAUDE_API_KEY)` | `no Anthropic API key: ANTHROPIC_API_KEY is not set (nor CLAUDE_API_KEY); set it to your key, or judge through Claude Code instead with judge_backend = "cli" in the repository's .toki/config.toml` |
| `adapters/claude_cli_judge.py` (T) | ``no `claude` CLI on the PATH`` | ``the `claude` command is not on the PATH, and this config judges through it: install Claude Code and sign in, or judge through the Anthropic API instead with judge_backend = "api" in the repository's .toki/config.toml and ANTHROPIC_API_KEY set`` |
| `adapters/claude_cli.py`, error result (T) | `error result: '<text>'` | ``error result: '<text>'; run `claude -p hello` to see whether Claude Code works and is signed in`` |
| `adapters/claude_cli.py`, failed exit | `exit <n>: '<stderr>'` | ``exit <n>: '<stderr>'; run `claude -p hello` to see whether Claude Code works and is signed in`` |
| `adapters/claude_cli.py`, timeout | `timed out after <n>s` | `Claude Code gave no answer within <n> s; try again later` |
| `adapters/claude_cli.py`, cannot start | `could not run the CLI: <e>` | ``cannot run the `claude` command (<e>): install Claude Code`` |
| `adapters/claude_judge.py`, API status (T for 401) | `API error <code> (request <id>): <message>` | the same, then `; <fix>`: 401 `the API key was refused; check ANTHROPIC_API_KEY`; 403 `the API key may not use this model; check ANTHROPIC_API_KEY and judge_model`; 429 `the API is limiting this key's requests; try again in a minute`; 500 and up `the service is busy or down; try again later`; others `check judge_model in the config` |
| `adapters/claude_judge.py`, connection | `connection failed: <e>` | `connection failed: <e>; check the network connection and try again` |
| `adapters/home.py` `repo_root` (T) | git's stderr, e.g. `fatal: not a git repository (or any of the parent directories): .git` | `<path> is not in a git working tree: run toki inside a repository, or name one with -C PATH`; a path that is no directory: `there is no directory <path>: name a repository with -C PATH` |
| `adapters/home.py` `commit_of`, `adapters/git_repo.py` `resolve` (T) | git's stderr / `git rev-parse failed: <stderr>` | ``no commit named '<rev>' in this repository: give a branch, tag or commit that exists (`git log --oneline` lists them)`` |
| `adapters/home.py` `merge_base` (T) | git's stderr (empty) | `HEAD and <main> share no commit, so there is no base to check your work against: name the branch it started from with --main, or check two commits with --commits A..B` |
| `adapters/home.py`, git not installed | a Python traceback (`FileNotFoundError`) | `cannot run git (<why>): install git` (`git_repo.git_missing`, the one wording for `home.py` and `git_repo.py`; raised as each one's `GitMissingError`, never rewrapped as "no commit named …" or "share no commit") |
| `adapters/home.py`, any other git failure | git's stderr alone | `git failed: <stderr>` |
| `adapters/home.py` lock (T) | `one run has held <path> for over <n> s` | `another toki run has held this repository's lock (<path>) for over <n> s: run again once it ends, or wait longer with --wait SECONDS` |
| `adapters/home.py` home refused (T) | unchanged: `the home <dir> is inside <what>, <tree>: runs and indexes quote the code checked, so they stay outside it; name a home elsewhere with --home or TOKI_HOME` | |
| `adapters/sqlite_store.py`, schema refused (T) | unchanged (already names the `rm -f` that deletes it) | |
| `adapters/sqlite_store.py`, cannot open | `cannot open <path>: <e>` | `cannot open <path>: <e>; check that its directory can be written, or name another home with --home` |
| `adapters/sqlite_store.py`, not a store | `<path> is not a toki store` | `<path> is not a toki store: move it away, or name another home with --home` |
| `adapters/hf_embedder.py`, model will not load | `cannot load <model>: <e>` | `cannot load the embedding model <model>: <e>; the first run downloads it from Hugging Face, so check the network connection and the free disk space` |
| `adapters/voyage_embedder.py` (experiments only) | `VOYAGE_API_KEY is not set` | `VOYAGE_API_KEY is not set: set it to your Voyage AI key` |

## Pipeline

| Where | Old | New |
|---|---|---|
| `pipeline.NothingToIndexError` | `pipeline: no unit at <commit> passes the F4 filter` | `<commit> has no TypeScript function large enough to index (tests and generated or vendored files are left out)` (`pipeline.NO_CODE_TO_INDEX`) |
| `pipeline._require_build`, no build (T) | `the store holds no index; run `toki index` first` / `no index of --base <commit> for config '<v>' and embedder <e>; run `toki index --rev <commit>` with this config on this machine first; indexed, newest first: …` | ``there is no index of <commit> for config '<v>' and embedder <e>; build one with `toki index --rev <commit>`, with the same -C, --home and --config as this run; no commit is indexed yet`` (or `; indexed: <commit> (config …), …`) |
| `pipeline._load_index`, no transform | `no transform stored for config '<v>' and embedder <e>` | ``the index of <commit> is incomplete: no vector transform is stored for config '<v>' and embedder <e>`` (the check then adds the exact rebuild command) |
| `pipeline.BudgetExceededError` (T) | `time budget of <n> s ran out before <stage>` | `the check used up its <n> s of time; to give it longer, raise time_budget_s in the repository's .toki/config.toml` (the step it stopped at is the check's "failed while …") |
| `pipeline` prune error | `<ErrorClass>: <adapter>: <message>` | the reason alone |
| internal stage invariants (`group`, `embed`, `search`, `suppress`, `align`, `judge`, `merge_emit`), `_check_embedder` | unchanged: reached only through a bug or an experiment's wiring; shown as the reason of a failed check | |

## `cli.py`

| Where | Old | New |
|---|---|---|
| bad config, every command but `check` (T) | `toki: bad config: <file>: <key>: <why>` | `toki <command>: bad config: <file>: <key>: <why>; fix it, or name another with --config` |
| a command's own step failed (no repository, say) | `toki <command>: failed at <step>: <message>` | `toki <command>: <reason>` |
| `index` / `sweep` failure | `toki index: <adapter>: <message>` | `toki index: <reason>` (`toki sweep: <reason>`) |
| `index`, nothing to index | `toki index: nothing to index: pipeline: no unit at <commit> passes the F4 filter` | `toki index: nothing to index: <commit> has no TypeScript function large enough to index (…)`; JSON `reason` the same |
| `index`, old builds not pruned | `toki index: indexed, but old builds were not pruned: <ErrorClass>: <message>` | `toki index: indexed, but old indexes were not deleted (<reason>); they only take disk space, and the next new index tries again` (also `check`'s warning, `commands.not_pruned`) |
| build line (stderr, every first build) | `toki <command>: building an index of this commit, which can take a few minutes` | `toki <command>: building an index of <the main branch / the --commits base / --rev>, which can take a few minutes` |
| `check`, findings | `toki check: <n> finding(s)` | `toki check: 1 finding` / `toki check: <n> findings` |
| `check`, not checked | `toki check: not checked: no function at the base, <commit>, passes the noise filter, so there is no index, and the new code was not checked, not even against itself` | `toki check: not checked: the commit your work is compared with, <commit>, has no TypeScript function large enough to index (…), so there is nothing to compare your work with` |
| `check`, rebuild hint | `toki check: the base's index may be missing or damaged; rebuild it with <cmd>` | `  The index it uses may be missing or damaged; rebuild it with <cmd>` |
| `check`, no main branch | `… on origin: nothing was checked; name this repository's main branch with --main` | `…, locally or on origin; name this repository's main branch with --main` (the first line says it was not checked) |
| `sweep`, nothing to index | stdout `toki sweep: nothing to sweep at <commit>: no code to index`, and again on stderr `toki sweep: nothing to sweep: no unit at <commit> passes the noise filter` | stdout only: `toki sweep: nothing to sweep: <commit> has no TypeScript function large enough to index (…)` |
| `sweep`, groups | `toki sweep: <n> group(s) of copies to look at in <commit>` | `toki sweep: 1 group / <n> groups of copies to look at in <commit>` |
| `sweep`, every judge call failed | `toki sweep: every judge call failed (<n>); nothing was judged`, plus stderr `<n> of <n> judge calls failed; judging stopped after 3 failed calls in a row; the store's failure events (step judge) say why` | stdout only: `toki sweep: every judge call failed (<n>), so nothing was judged: <the last reason>`; the report's `judge_error` holds the reason |
| `sweep`, some judge calls failed | `toki sweep: <f> of <c> judge calls failed[; judging stopped after 3 failed calls in a row]; the store's failure events (step judge) say why` | `toki sweep: <f> of <c> judge calls failed[, so judging stopped after 3 failures in a row]; the last: <reason>` |
| `sweep`, no unit in scope | `toki sweep: no function in scope of <n> built; check source_roots ('lib',)` | `toki sweep: none of the <n> functions indexed is under the source folders the config names (lib), so none was swept; name this repository's source folders in source_roots, in its .toki/config.toml` |
| `sweep`, budget skipped groups | `toki sweep: judged <j> of <g> groups; <k> groups left unjudged by sweep_judge_budget (<b> calls)` | `toki sweep: <k> groups left unjudged: a sweep makes at most <b> judge calls; to judge more, raise sweep_judge_budget in the repository's .toki/config.toml` |
| `sweep --out` cannot write (T) | `toki sweep: cannot write <file>: [Errno 17] File exists: '<file>'` | `toki sweep: cannot write <file> (File exists); give --out a path you can write` |

## `commands.py` (`check`, `history`)

| Where | Old | New |
|---|---|---|
| unexpected error in `check` | `<ErrorClass>: <message>` | `a bug in toki stopped it (<ErrorClass>: <message>); please report it` |
| `history`, an unreadable run | `run.json holds no status this script writes` | `run.json holds a status this toki does not know` |
| `history`, change not marked right | `<id> is marked as leading to a change but not as right: not counted as one` | `<id> is marked as leading to a change but not as right, so it is not counted as one; if it is right, mark it so in its answers.json` |

## Added in S8 (`toki answer`)

| Where | Old | New |
|---|---|---|
| `history`, change not marked right | (S7's text above) | `… if it is right, record it with ` + "`toki answer <id> right --changed`" + ` |
| `check`, a run that showed findings | `Record each finding's answers in answers.json. Under user, write only what the user said, …` | `Record your decision on each finding with ` + "`toki answer <finding> --agent --decision reuse|extract|keep --evidence TEXT`" + `, and only what the user said with ` + "`toki answer <finding> right|wrong [--changed|--no-change] [--note TEXT]`" + `.` |
| `answer`, no such finding (T) | new | `toki answer: no saved run of this repository showed a finding '<id>'; give the id toki check printed (toki history lists the findings not yet read)` |
| `answer`, a start two ids share (T) | new | `toki answer: '<start>' starts the ids of <n> findings (<ids>); give more of the id` |
| `answer`, no such run (T) | new | `toki answer: this repository has no saved run '<run>' in <runs>; leave out --run to answer in the latest run that showed the finding` |
| `answer`, forms mixed (T) | new | `toki answer: --agent records the agent's answer, which takes no <flags>; toki answer --help shows both forms` (also: `the agent's answer needs both --decision and --evidence`, `--evidence records the agent's answer: add --agent`, `say whether the finding is right or wrong, as the user answered it`) |
| `answer`, cannot write | new | `toki answer: cannot write the answer: <error>` |
| `answer`, answers.json history cannot read (T) | new | `toki answer: cannot read <run>/answers.json (<error>), so toki history does not count its answers either and a finding that run showed cannot be answered; fix the file by hand, in the shape toki check wrote it, or answer in another run with --run` |

## Added in S9 (`toki status`)

Each problem `status` reports ends with its fix. Most reuse a message above: the refused
store (its `rm -f` command), the missing API key or `claude` command, a bad config, a
refused home, no merge base, and the check's `source_roots` warning. New:

| Where | Old | New |
|---|---|---|
| `status`, no commit yet (T) | new | `a check compares your work with a commit of the main branch; commit some code first` |
| `status`, no main branch (T) | (the check's failure, as a check step) | `no main branch found: origin/HEAD names none, and there is no main or master branch, locally or on origin; name this repository's main branch with --main` (now `commands._no_main`, shared with `check`) |
| `status`, the judge | new | `<model> through Claude Code's `claude` command` (or `the Anthropic API`) `; check and sweep send the code they compare to Anthropic, whose Claude model judges each pair: run them only on code you may send there` (`commands.SENDS_CODE`) |
| `status`, first line | new | `toki status: ready; toki check and toki sweep can run here`, or `toki status: <n> problems to fix first, each with its fix below` |
| `status`, things found | new | `none built yet; the first check builds one, which takes a few minutes`; `none yet of <commit> under this config, so the next check builds it, which takes a few minutes`; `not made yet; the first check makes it`; `<model>, not downloaded yet; the first index build downloads it`; `this repository has no .toki/config.toml of its own`; `the repository's .toki/config.toml is not used, as --config names another` |
| `adapters/sqlite_store.py`, a read-only open fails (`status`) | new | `cannot open <path>: <why>; check that it can be read, or name another home with --home` |

## Added in S10 (`toki setup`)

| Where | Old | New |
|---|---|---|
| `setup`, first line | new | `toki setup: wrote <files>`; `toki setup: wrote nothing, as no one could be asked; run ` + "`toki setup --yes`" + ` to write what is shown below, or run ` + "`toki setup`" + ` on a terminal to be asked`; `toki setup: wrote nothing, as you said no`; `toki setup: nothing to write; this repository is set up` |
| `setup`, each file | new | `would be created` / `created` / `not created, as you said no`; `would get the toki section` / `toki section added`; `would have its toki section replaced with the current one` / `toki section replaced with the current one`; `left as it was, as you said no`; `already holds the current toki section`; `kept as it is; the checks below read it` |
| `setup`, questions (stderr) | new | `toki setup would add this section to CLAUDE.md or AGENTS.md, to make coding sessions run toki check:` then the section, then `Write it to CLAUDE.md or AGENTS.md? [1 CLAUDE.md, 2 AGENTS.md, N]`; `toki setup would create <file> with:` (or `add to <file>:`, `replace the toki section of <file> with:`) then the text, then `Write <file>? [y/N]` |
| `setup`, where code goes | new | `Check and sweep send the code they compare to Anthropic, whose Claude model judges each pair: run them only on code you may send there.` (`commands.SENDS_CODE`) |
| `setup`, `--config` names a file (T) | new | `toki setup: --config names the file <path>, but setup writes a .toki/config.toml that extends a shipped config; name one, such as --config v2, or leave --config out` |
| `setup`, a file cannot be read or written (T) | new | `toki setup: cannot read or write <path> (<error>), so it wrote nothing` (or `wrote <files>, then stopped`) `; check that you can read and write it, then run toki setup again` |
| `setup`, the shipped config named does not exist | new | `toki setup: bad config: no shipped config named '<name>'; shipped: …` (the config error S5 wrote) |
| `status`, config shipped with toki | `…; this repository has no .toki/config.toml of its own` | `…; this repository has no .toki/config.toml of its own, which toki setup writes` |

## Checked and left as they were

Start guide, the hidden `review`'s message, `--help` of every command (no ADR or
requirement number; tested), exit-code lines, `--wait` and `--commits` argument errors, the
`source_roots` warning, a refused home, config errors (S5: file, key, accepted values),
`toki history`'s lines, progress lines, the instructions' `answers.json` lines (S8 rewrites
them around `toki answer`). `instructions.md` now says "its first line says `failed` or
`not checked`" for the old "printed `failed open`".
