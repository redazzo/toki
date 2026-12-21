---
kind: record
date: 2026-12-20
status: current
---

# toki made to fit the principle of least surprise

**Date:** 2026-12-20 · **Status:** open: twelve sessions (S1 to S12) and the planning
session, run under autopilot on `fix/toki-least-surprise`, then two commits after them
([After the sessions](#after-the-sessions)); open as pull request #102, not yet merged.
**Design:** the amendments of 2026-12-20 to
[ADR-0039](../../../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md)
(decision 5: exit codes, `--json` failures) and
[ADR-0042](../../../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)
(decision 6: which file `toki setup` writes, and its questions). **Before it:**
[the CLI redesign](../2026-12-06-cli-redesign/README.md) and
[the rules from the tool](../2026-12-20-rules-from-the-tool.md).

toki 0.9.0 said and did things a newcomer would not expect: wrong text, Python words and
`[Errno N]` in messages, a traceback from `index` and `sweep`, options taken and ignored, a
setup question that replaced text it said it would add, and docs that disagreed with the
tool. The user called the list of messages "a bit of a muddle" and asked for a plan that
resolves all the oddities, so that toki's usage fits the principle of least surprise: one
coherent way toki speaks and behaves, not a list of patches. It was also to close A9 of the
CLI redesign, the user's review of toki's messages.

How it works now: the
[pipeline reference](../../../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy)
(the command line, its messages, exit codes and `--json` documents, `setup`), the
[spec's glossary](../../../specifications/toki-diff-driven-similar-function-detection.md#glossary)
(the words toki uses with a person), and the guides. This record holds what was built, in
what order, and what was decided on the way. The final message list is
[messages.md](./messages.md), and the walk-through on a throwaway repository is
[walkthrough.md](./walkthrough.md).

## The rules toki is held to

The planning session (S0) read every message, help text and line of output of the eight
commands, the first-meet docs and the three texts toki ships, with four reading agents, and
re-checked the main findings in the code: 61 findings, from which it wrote seven rules and
thirteen criteria.

1. A failure says what happened and ends with the step to take (ADR-0039, decision 1).
2. Only words a newcomer knows: no Python, no name of a part of toki, and one word for each
   thing (the [glossary](../../../specifications/toki-diff-driven-similar-function-detection.md#glossary)).
3. What toki suggests works: an option or command named in a message or help is one that
   command takes, and a default stated is the real one.
4. toki says what it did and what it left: nothing is skipped, ignored or replaced without a
   line saying so.
5. The same thing behaves the same way in every command: options, exit codes, `--json`
   failures, questions.
6. Before it writes over a person's text, the question says so.
7. The docs say what the tool does, in the tool's words.

Out of scope: new features (pruning saved runs, writing the suppression list, an uninstall
command, undoing `--planted`), what a finding's lines say and the rules for deciding one,
the pipeline and the configs, and the outcome words a caller reads (`toki check`'s first
line and every `--json` `status` value, which stay).

## What was built

All on `fix/toki-least-surprise`, cut from `main` at `8e9bd25`, uncommitted until the end.

| Step | What |
|---|---|
| S1 | The ADR amendments: no repository exits 2 in every command but `check`, which keeps 0; Ctrl-C prints one line and exits 130; `check --json`'s failure gains `error` (ADR-0039). With both `CLAUDE.md` and `AGENTS.md`, `setup` uses the one that holds a toki section; the file question only picks the file, and each write gets its own yes (ADR-0042). |
| S2 | One way a failure becomes text. `StepError` is a `TokiError`; `reason_of` words an `OSError` (the file and the system's words, a step by kind, no `[Errno N]`); `TokiError.fix` names the kind of fix (`WAIT`), and `commands.said` adds `--wait` only for a command that takes it; `cli._run` catches `TokiError` and `OSError` for every command, `cli.main` Ctrl-C. No command prints a traceback. |
| S3 | Embedding messages: a network failure in words with the host and `embedding_url`; HTTP 401 and 403 name the key variable; out of memory says to run one at a time; one function to index says two are needed. The GPU tensors are made inside the `try`, so running out of GPU memory is worded, not a bug report. |
| S4 | Index, store, git and sweep-file messages: damage carries `REBUILD`, and `check`, `index` and `sweep` name the rebuild command at any step; SQLite and git errors say what toki was doing and a step; the budget message names the config file to raise it in and the step that used the time (`MORE_TIME`); `.toki/sweep.toml` errors give git's reason and what the file should hold. |
| S5 | Config messages: type errors in a config file's words (`expected a whole number, got the text "10"`); range errors name the key, its value and the range; the path hint only for `--config`; the removed judge keys "no longer used". |
| S6 | The command line: an option a command does not take is refused before the command as after it (exit 2); no repository exits 2 but in `check`; `check --json` has `error`; help states the real defaults (`--main`'s order, `--wait` in seconds, `-C` and relative paths); `sweep --out` writes the umask's mode. |
| S7 | What `check`, `index`, `sweep` and the start guide print: `check` checks "the work on your branch, committed or not"; its second line names the main branch (`compared with <c>, where your branch left <main>, …`; `main` in `--json`); the `--commits` and `index --rev main` examples say what they do; "embedding model", "near copies", "functions and blocks"; the home said once in each exit-code line. |
| S8 | `toki setup`: the file by D3; each write's yes says create, add or replace, and warns that a replaced section's edits go; an answer it does not take is asked again with the answers it takes; the summary has a line for each file not written and why, for `--main` or `--config` not applied, and `next:`; the section is replaced with every other byte kept, CRLF included; the non-UTF-8 message fixed. |
| S9 | `history`, `answer`, `status`: "failed", "branches", "planted as tests", a config named by what it sets (`v6 with source_roots = ["src"]`), not a hash; `answer` shows each field it changed `(was …)` and says only what `history` will count; the help says the user's answer needs `right` or `wrong` (D6). |
| S10 | The three texts toki ships (the section, the rules, the skill): the `compared with` line, how long a check takes, exit 0 or 2, the exact `failed` and `not checked` prefixes, `right` or `wrong` in the user's answer, the check's `-C` and `--home` for `toki answer`; the skill gains what the section has. This repository's section and skill were re-written by `uv run toki setup --yes`. |
| S11 | The walk-through as a newcomer, on a throwaway repository outside the working tree, every command, help and failure ([walkthrough.md](./walkthrough.md)); the lines that failed a rule and took a few lines were fixed in place: "make", not "build", an index everywhere; `status` calls a home that cannot be written a problem; `setup --main <no such branch>` refused; `history`'s runs with an unreadable config get their own line; an option after a command refused by that command's own parser. The final message list ([messages.md](./messages.md)). |
| S12 | The first-meet docs (below), the spec's glossary, and close-out: the backlog, this record, CLAUDE.md's overview and **Shared code** and **Patterns** lines. |

The effort's diff, before the record: 71 files, about +3630/−1100, most of it tests.

Tests: `tests/test_messages.py` grew into the tests of the rules: every failure in the
message list run through the real command and read as the final printed text (it says what
happened and ends with its step); a filter over that text and over the whole output of every
command, on success and failure, for `[Errno`, Python names, parts of toki and the words the
glossary avoids; each `--option` a message or help names looked up in the command's parser;
Ctrl-C in every command; an option refused before and after the command; exit codes and
`--json` `error` by table; phrase tests holding the three shipped texts to the parser and to
the check's output. `tests/test_setup.py` answers the questions as a person types them and
keeps a CRLF file byte for byte.

### The first-meet docs (A12)

Each item of the S0 findings on the docs, and its fix, in `README.md`, `site/`, and the
guides for installing, checking, sweeping, upgrading and the first section of changing the
configuration:

- **Said what the tool does not do:** "every command" takes `--json` (not `instructions`);
  "check uncommitted work" (the whole branch, committed or not; the checking guide's
  heading too, with the old anchor kept); `--commits main..my-branch` (now `HEAD~1..HEAD`,
  B against A as given, and `--main` with it refused); options "before or after the
  command" (only for a command that takes it); `setup`'s questions (the file question, and
  each file's own yes); no terminal "and no `--yes`" (`--json` asks no one too); `setup
  --config` takes a shipped config's name, not a path; "the folder its last lines name"
  (the `Run saved in` line); `time_budget_s` "1800 s in the shipped configs" (120 s in
  `v0`); `index --rev main` "pre-warms"; "only `setup` writes files, and always asks" (not
  with `--yes`, and `sweep --out` writes its file); "every check writes a run folder" (one
  that gets that far); the installed commit "cannot be seen" (each run's `run.json` has it).
- **Disagreed with each other:** how long a check takes (a few minutes the first time,
  under a minute after); the install size (one figure); where the data is when uninstalling
  (the whole order, and `toki status` names the folder); the README's `uv run` (the
  installed tool's commands, `uv run` for a checkout); which command shows a config took
  (`toki status`, then `toki history`); exit codes (the site's command page states the one
  rule, and each `--help` its own).
- **Steps no doc gave:** how the home grows and that saved runs are kept; what to commit
  after `setup`, and that nothing goes in `.gitignore`; which source folders `setup` looks
  for; that the sweep, or the first check, downloads the model and makes the first index,
  so `setup`'s "not downloaded yet" and "none made yet" are expected; that outside a
  repository `check` exits 0 and the others 2; how to remove toki from one repository or
  wholly; that `roll_up` is in the JSON report only; that the configuration guide is a
  developer's procedure after its first section.
- **Several names for one thing:** shipped config (not preset), home, the section, the
  rules, cut, function or block (not unit or piece), the commit your work is compared with
  (not base, but where the output itself says `base`), proven copy, embedding model, branch
  (in `history`), and "make" an index. The site's *How it works* page keeps "unit", which
  it defines with its figures.

## Decisions taken along the way

- **No repository exits 2, but `check` keeps 0 (D1).** ADR-0039 said 2 is "a bad command
  line, config or home", and no repository there is a mistake in what toki was given; `check`
  only reports, and a hook must not stop on it. The user's approval of the plan carried it.
- **Ctrl-C: one line, `toki <command>: stopped`, exit 130 (D2),** the shell's own code for an
  interrupt, rather than exit 1 with no amendment.
- **`setup` uses the file that holds the section (D3),** and asks only when neither or both
  do, where it asked on every run with both files.
- **An option a command does not use is refused before the command too (D4),** with exit 2;
  it was taken and ignored there (`toki --wait 5 status`). Assumed under autopilot.
- **`check --json` gains `error` and keeps `failure` (D5),** so nothing a caller reads goes.
  Assumed.
- **The user's answer still needs `right` or `wrong` (D6),** since `toki history` counts a
  change only for a finding marked right; the help and the rules were corrected instead.
  Assumed. The words became `copy` and `not-copy` after the sessions
  ([After the sessions](#after-the-sessions)); the rest of D6 stands.
- **The file question only picks the file; each write has its own yes (D7),** one more
  question when it asks at all. Assumed.
- **No second working check of the shipped texts (D8):** no rule changed, ADR-0042's
  decision 1 allows rewording, and the walk-through followed the texts to the letter.
  Assumed.
- **A home inside the repository stays refused (D9).** It limits what a person may do, so
  it was raised with the user; it was not answered during the sessions, and nothing
  changed. At the pull request's review (2026-12-21) the user chose to allow a home inside
  the repository checked and to keep refusing one inside toki's own checkout (ADR-0034,
  decision 8). That change was made on this branch after the review, with
  [ADR-0043](../../../decisions/0043-a-home-may-be-inside-the-repository-checked-and-git-ignores-it.md)
  superseding ADR-0039, decision 2: each repository's folder under the home holds a
  `.gitignore` of `*`, so git never adds it. A warning while git did not ignore it was built
  first and dropped for that, at the user's choice.
- **Left as they are, each said in the help or the docs, with a backlog entry (D10):** saved
  runs are never pruned; `--planted` cannot be undone; argparse's shortened options,
  `--version` only before the command, `sweep --out -`; relative paths read from where toki
  runs, not from `-C`; `check`'s and `history`'s warnings on stdout; `status` and `setup`
  exit 2 beside a `status` of `problems` or `ok`. Each is a convention or a feature, not a
  wrong statement. Assumed.

## After the sessions

- **The user's answer became `copy` or `not-copy`** (commit `eb4f589`), with `right` and
  `wrong` still taken and stored as before. Asked after a list of the agent's decisions, "is
  each right?" was read as "is the agent right?", so batches of "agree" were recorded as real
  copies. The rules and the skill now ask whether each is a real copy or re-write, and
  `history` says "answered by a person" and "real copies", with its `--json` keys unchanged.
  [messages.md](./messages.md) was brought up to date for it.
- **The pull request's review** (2026-12-21) led to four fixes: a model or tokenizer that
  cannot load is said in the first sentence of what transformers said (it put its advice to
  its own callers, about a local folder and `config.json`, on the same line); `setup` beside
  a refused config or home no longer says "this repository is set up", and its next step is
  to fix that, not to commit; `setup` checks `--main` once, not twice; and the command line reads its commands from its own map,
  leaving one private argparse name (`_flags_of`). The upgrading guide now says that
  `history --json`'s `config` strings changed.
- **The user's review of the message list** (2026-12-21) found three wrong statements and
  wording that would puzzle a newcomer, all fixed in [messages.md](./messages.md):
  - `answer --run` said "that run showed a finding" when it showed none; `status` lacked a
    verb with no `source_roots`; and the no-merge-base step said `--commits` to `status`,
    which does not take it (now `toki check --commits A..B`).
  - Clearer steps: `history`'s warning says what is not counted (leading to a change);
    the `exclude_globs` warning says to set `exclude_globs` in the repository's config; the
    `extends` errors name the `[repository]` table; a `--main` that names no branch asks for
    one that exists; `sweep --help` says it reads the commit only, not uncommitted work, and
    no longer says "nothing judges them".
  - The glossary's words: "index", not "build"; "format version", not "schema"; no
    "transform"; "a list of text" and "a path from the top of the repository" in
    `.toki/sweep.toml`'s errors; "a pair set aside as answered", not the suppression list;
    a module glossed where it is named; "git repository", not "working tree".
  - One word for each thing: "folder", "reads", "led to an approved change", double
    quotes in TOML, and `setup`'s "asking before each" and "the checks below found a
    problem".

## Changes from the plan

- S3 and S4 each ran past the session size guide (about 500 lines, most of them tests), and
  were taken as within the plan.
- `setup --main` naming no branch, left open in S8, was refused in S11.
- The walk-through fixed nine lines in place rather than pausing; one finding needed more
  than a few lines and went to the backlog (`sweep` and uncommitted work).
- A record links to a backlog entry this effort deleted (the message test and the
  ignored-keys warning): its link now points here, as the entry's work is done. The
  families record's line on the GPU-memory entry, deleted in S3, says it was done.

## What is left

- Nothing for A13: the user reviewed the message list ([messages.md](./messages.md)) on
  2026-12-21 ([After the sessions](#after-the-sessions)) and signed it off, as fixed, on
  2026-12-22, which closes A9 of the CLI redesign and A13 here. The definition of done's
  "someone new to toki can use it" still waits on toki's first use on real work in the
  trial repository.
- A finding's own lines still say "other units near the new one" and `(base …)`: what a
  finding says was out of scope.
- Saved runs are never pruned — [backlog entry](../../../backlog.md#saved-runs-are-never-pruned)
- An answer cannot undo `--planted` —
  [backlog entry](../../../backlog.md#an-answer-cannot-undo---planted)
- `toki sweep` says nothing of uncommitted work —
  [backlog entry](../../../backlog.md#toki-sweep-says-nothing-of-uncommitted-work)
- Command-line conventions kept as they are —
  [backlog entry](../../../backlog.md#command-line-conventions-kept-as-they-are)

### Backlog

Closed by this effort: "A check that runs out of GPU memory asks for a bug report" (S3), "A
wrong `-C` exits 1, not 2" (S6), "The message test does not cover the ignored-keys warning"
(S12: the test now reads the whole output of every command, the warning included), and the
part "Run folders are not written with `files.write_json`" (already done in the code).
Corrected: the notes that `toki status` flags `source_roots = []` and that an install does
not record its commit; the entries on `setup`'s skill with `AGENTS.md` and on adapter
messages that name options.
