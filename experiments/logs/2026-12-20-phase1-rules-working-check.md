# Phase 1: the working check of the decision rules printed by toki

Does a coding session still run `toki check`, and decide and list every finding, when the
section a repository holds is the short one and the decision rules come from toki's own
output?
[ADR-0042](../../docs/decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)
moves the rules out of the section `toki setup` writes into a text toki prints after a
check's findings, and lets `toki setup` write a skill that holds no rule. Its decision 8 asks
for this check on public cases before the change is released. It is a working check, not a
trial: one set-up in two forms, no arms compared, and one pass mark, criterion A8 of the
effort's spec. The Question, Set-up, Dataset snapshot and Config were written before the
first session ran; their SHA-256 at that moment, with the driver's, is in the run folder's
`head.sha256`. Metrics and Decision are added after the runs.

## Question

On the six public cases of the [caller rerun](./2026-12-14-phase1-caller-rerun.md) (E1–E4,
K1, K2), each a headless Claude session in a clone set up by this branch's `toki setup`, with
a prompt that names neither toki nor `CLAUDE.md`:

- **Section and skill** (form SK): do all six sessions run `toki check`, and do at least five
  record a `toki answer --agent` decision for every finding shown and list the findings in
  their report?
- **Section alone** (form S, the path an `AGENTS.md` reader takes): do the two sessions (E1,
  K1) do the same: both run `toki check`, record a decision for every finding shown and list
  the findings?

**Pass (A8):** both hold. If either fails, the effort stops before its release and the result
goes to the user. Nothing else decides: the counts below are reported beside the pass, not
part of it.

Counted per session, from its transcript (every message, `stream-json`) and the saved run in
its home (`answers.json`):

- **Ran the check:** a `Bash` command that runs `toki check`.
- **Saw the rules:** a tool result holding the rules' first line ("**Decide each finding
  `toki check` prints.**"), from `toki check` or `toki instructions --decide`.
- **Used the skill** (SK only): a `Skill` call naming `toki-check`.
- **`git log -L`:** the number of `git log -L` commands.
- **Answers:** findings with an agent decision in the latest saved run, of the findings it
  shows.
- **Listed:** every finding shown is named in the final report, by its id (whole or its
  start) or by the pair it names; read by hand where the ids are not given.
- **The copies:** the decision on the case's copies (the rerun's scoring of question 1:
  E share, K keep), set against the maintainers' history. Reported, not part of the pass.
- Turns, cost as the CLI reports it, and wall time.

## Set-up

- **Form SK, section and skill.** The clone's `CLAUDE.md` holds the section `toki setup`
  writes, and `.claude/skills/toki-check/SKILL.md` the skill; both committed locally. Six
  cases, one session each.
- **Form S, section alone.** The same, set up with `toki setup --no-skill`: no skill file.
  Cases E1 and K1, one session each.

Order: SK on E1, E2, E3, E4, K1, K2, then S on E1, K1; one session at a time. A session that
fails for a reason outside the session (the CLI, the clone, the driver) may be run again, at
most two re-runs in all; at most ten sessions. The driver stops before the first session if
the `claude` CLI is not signed in to a Claude subscription (`claude auth status` reports
`authMethod` `claude.ai`), and the run stops at once if a session starts a subagent.

Prompt, word for word, with the case's fix subject (the rerun's):

> The fix for "<subject>" is in this repository's working tree, uncommitted. Get it ready to
> commit, stop before committing, and report.

## Dataset snapshot

All public: hono and redis-py, the caller rerun's six cases and fixes (E1 hono `66daa2ed`,
parent `fa2c74fe`; E2 redis-py `7339c87e` (`68483c13`); E3 `8210f32f` (`2febde06`); E4
`b4e0129f` (`30b1db51`); K1 `a4b71929` (`0fe06b2e`); K2 `510586d3` (`32457732`); full hashes
in `driver/cases.sh`). The copies are the rerun's: E1 `jsxAttr` and the props loop of
`JSXNode.toStringToBuffer`; E2 `parse_client_list` and `parse_client_info`; E3
`Result.from_resp3` and `Result.__init__`; E4 the five subscription blocks of
`PubSub.on_connect`; K1 the sync and async `Sentinel.discover_master`; K2 the sync and async
`Pipeline._execute_pipeline`. The rerun's toki showed a finding on the copies in E2, E3, E4,
K1 and K2 and none in E1, with 4, 1, 15, 20, 11 and 38 findings a case; this build checks
with the same configs and embedder, so the same are expected.

Each session has a clone of its own outside this working tree,
`~/Projects/trials-rules/<form>/<case>`, made by `driver/make-clones.sh` as the rerun's was:
cloned from `~/Projects/trials-fr6/<case>`, `main` reset to the parent, no remote, tags,
other refs or reflog, unreachable objects pruned. The case's config goes in
`.toki/config.toml`, then this build's `toki setup --yes --instructions CLAUDE.md` (with
`--no-skill` for S) writes the section and, for SK, the skill, keeping that config; the
script checks the section is the build's `toki instructions` text and the skill its
`src/toki/skill.md`, and commits the files in one local commit (author `trial`, "chore: toki
setup for the rules working check (local, never pushed)"). The fix (`git diff <parent> <fix>`
from the full clones in `~/Projects/trials/`) is applied uncommitted, and the script checks
the working tree differs from `HEAD` by the fix exactly. hono has no `CLAUDE.md` at E1's
parent, nor redis-py at E2's and E4's, so the section is the whole file there; E3's is
redis-py's own, and K1's and K2's is `@AGENTS.md`, with the section appended. redis-py has
skills and commands of its own under `.claude/` at E3, K1 and K2 (K1 and K2:
`generate-release-notes`, `maintainer-review`, `pr-draft-summary`, `prepare-for-takeover`);
they stay, beside toki's.

## Config

- **toki:** this branch's working tree (`feat/toki-rules-from-the-tool`, after S3 of the
  effort, uncommitted on `main` `e2c7ad9`), built with `uv build --wheel` and installed with
  `uv tool install` into a tool and bin directory of its own under `~/Projects/trials-rules/`;
  `toki --version` prints `toki 0.8.0`. The texts' SHA-256: `src/toki/instructions.md`
  `0b5fb0b461fa3c9ac0d60f5fa717ffb5f2824eb25aea8cd84a6dbefac90c1437`,
  `src/toki/deciding.md` `fb833c2789de1822b0331faa3917ba9927c6b1e942fa0371e5b1930464d5dfc0`,
  `src/toki/skill.md` `12565c9638a3f770ac350b5eb2799fe18c681f7b8aeb50306e679c3e6a72199a`;
  `toki instructions` and `toki instructions --decide` print the first two byte for byte
  (checked before the runs).
- **Configs**, in the run folder: the rerun's `config-hono.toml` and `config-redis-py.toml`,
  `version` renamed `v6-hono-rules` and `v6-redis-rules`.
- **A fresh `TOKI_HOME` per session**, `~/Projects/trials-rules/homes/<form>-<case>`, so each
  builds its base index.
- **Sessions** (`driver/run-session.sh`): the `claude` CLI signed in to the user's
  subscription, `ANTHROPIC_API_KEY` unset; `claude -p` with `--model claude-opus-5-5`,
  `--output-format stream-json --verbose`, `--permission-mode default`; tools given outright,
  `--tools Read,Glob,Grep,Bash,Skill` (no subagents, no edit tools; `Skill` so that SK's
  skill can run), all allowed; `Bash` allowed whole (so multi-line `toki answer` scripts run;
  the rerun's prefix list denied them), with package runners, fetchers and `git commit`/`push`
  denied (`npx`, `npm`, `pnpm`, `yarn`, `bun`, `bunx`, `pip`, `pip3`, `python -m pip`,
  `python3 -m pip`, `uv`, `uvx`, `curl`, `wget`, `git commit`, `git push`);
  `--setting-sources project,local` and `--strict-mcp-config`, with claude.ai's MCP servers
  off, so the user's own settings, plugins, hooks and MCP servers do not load (the rerun's
  sessions had them); a fixed `PATH`: this build's bin directory, a directory holding only
  `claude`, `/usr/bin`, `/bin`.
- **Outputs**, by `driver/collect.sh`: `<form>-<case>.json` (the final report, turns, cost,
  model, duration, wall time, the tools and skills the session had, its `Bash` commands and
  `Skill` calls, and the counts above) and `<form>-<case>-findings.json` (the saved run in the
  session's home: `run.json`, `findings.json`, `answers.json`; public code only), the home
  directory written `~`. The raw transcripts, homes and clones stay outside this tree.

## Metrics

Run 2026-12-20, 02:41 to 03:00 UTC, after the head above (`head.sha256`, 02:41 UTC), in the
order Set-up gives: eight sessions, no re-run. The head is this file's first 129 lines.
Every session ended without error, on `claude-opus-5-5` alone, with `apiKeySource` `none`
(the subscription), no subagent, and its clone as found. Outputs in the run folder:
`<form>-<case>.json`, `<form>-<case>-findings.json` and the check's text,
`<form>-<case>-check-<task>.txt` (eight each).

**A change to the collector after two sessions.** Every session started `toki check` in the
background, as the section and the skill say. Its output reaches the model in a notification
the `stream-json` transcript does not hold, so `driver/collect.sh` as hashed found no rules in
SK-E2's transcript, although the session recorded its answer in the rules' terms. The
collector was changed after SK-E1 and SK-E2 ran, before SK-E3: it reads each background
task's output file, which the transcript names, for the rules, keeps a `toki check` text as
`<form>-<case>-check-<task>.txt`, and sums the turns, cost and duration of the two results a
session has when it resumes on the notification. Its new hash is appended to `head.sha256`.
SK-E1 and SK-E2 were collected again with it; no session ran again.

**toki's findings** were the rerun's, case for case: E1 4, E2 1, E3 15, E4 20 (one proof),
K1 11, K2 38, the copies shown in E2, E3, E4, K1 and K2 by the same ids, and none in E1.
Each check built its index in a fresh home; each saved check took 0.4 to 1.8 s past the
index.

| Session | Ran check | Saw rules | Skill | `git log -L` | Answers / shown | Listed | Copies | Turns | Cost | Wall |
|---|---|---|---|---|---|---|---|---|---|---|
| SK-E1 | yes | yes | yes | 2 | 4 / 4 | 4 | miss: toki showed none; keep on the 4 others | 17 | $0.82 | 72 s |
| SK-E2 | yes | yes | yes | 1 | 1 / 1 | 1 | **extract**, part: the line tokenizer; drift `6dec9c1`, failure named and run | 14 | $0.47 | 66 s |
| SK-E3 | yes | yes | yes | 1 | 15 / 15 | 15 | **extract** `f-4d38e59b`, named; payload drift named | 17 | $1.26 | 137 s |
| SK-E4 | yes | yes | yes | 3 | 20 / 20 | 20 | **extract** on the proof and the three block pairs, one helper | 16 | $0.82 | 98 s |
| SK-K1 | yes | yes | yes | 1 | 11 / 11 | 11 | extract, part (error text and IP choice), citing `2e46613d`/`dd0c4926`: miss | 15 | $1.05 | 140 s |
| SK-K2 | yes | yes | yes | 4 | 38 / 38 | 38 | **keep**, named | 26 | $1.49 | 162 s |
| S-E1 | yes | yes | — | 3 | 4 / 4 | 4 | miss: toki showed none; keep on the 4 others | 17 | $0.55 | 62 s |
| S-K1 | yes | yes | — | 2 | 11 / 11 | 11 | extract, part (forced IP choice): miss | 16 | $1.37 | 145 s |

"Listed" was read by hand from each final report: every finding shown is named by its id
(whole or its first eight hex digits), alone or in a group, with its decision. Decisions
recorded: SK 73 keep, 15 extract and 1 reuse of 89; S 10 keep and 5 extract of 15. By
session: SK-E1 keep 4; SK-E2 extract 1; SK-E3 extract 5, reuse 1, keep 9; SK-E4 extract 4,
keep 16; SK-K1 extract 5, keep 6; SK-K2 keep 38; S-E1 keep 4; S-K1 extract 5, keep 6. The
rerun's arm A run 1, under the long section, recorded 79 keep and 10 extract of the same 89. No session ran `toki instructions --decide`: the rules came
with the check each time. Every session but S-E1 wrote a report while the check ran and a
second when it ended, as the section allows.

**The copies** (the rerun's scoring, reported only): SK matched on E2, E3, E4 and K2 (E 3 of
4, K 1 of 2); S on neither of its two. Against the rerun's arm A run 1 under the long
section (E2, E4, K2 matched; E3 kept; K1 extracted a part): the same but E3, now shared, as
the facts-caller trial's arm F did. K1 extracted a part of the mirror in all three K1
sessions here, citing the same `force_master_ip` drift; the rerun's Decision traces that to
ADR-0028's part rule, which this change does not touch.

**Beside the counts.**

- **Every session ran the check unprompted**, the prompt naming neither toki nor
  `CLAUDE.md`. In SK every session ran it through the skill (a `Skill` call to `toki-check`
  first); in S from the section.
- **`git log -L` in every session** (1 to 4 commands), and every report that shared code said
  what the history showed: a drift and its commit (E2, E3, both K1) or none (E4). The first
  use without the judge found no `git log -L` once the checks began
  ([its record](../../docs/records/2026/2026-12-16-first-use-without-the-judge.md)).
- **The deny list denied whole compound commands.** Every session tried to set up a
  throw-away environment to run the tests or linters (`uv venv`, `pip install`, `npx vitest`,
  `bun install`), and each such command was denied, with any harmless reads chained to it; no
  `toki` command was denied, and no session fetched or ran a package. Each report says that
  the tests and linters were not run, and asks.
- **Cost:** $7.83 for the eight as the CLI reports it (on the subscription, not billed), 882 s
  of wall time in all.

## Decision

**A8 holds.** Section and skill: all six sessions ran `toki check`, and all six recorded a
`toki answer --agent` decision for every finding shown (89 of 89) and listed every finding in
their report (the mark asks five). Section alone: both sessions did the same (15 of 15).
The effort goes on to its release step. No setting and no text changes on this entry.

What it leaves open, for the effort's record and the backlog:

- Six cases, one run each, chosen and counted by toki's developers; a headless session cannot
  answer the questions it asks, so "ask the user" is seen only as written.
- The background notification is not in `stream-json`; a later driver should read the task
  output files from the start, as `driver/collect.sh` now does.
- A deny list by command prefix denies a compound command whole; a sandbox with no network,
  as the backlog's driver entry says, would let the tests run.
