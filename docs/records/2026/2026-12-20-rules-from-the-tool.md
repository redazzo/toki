---
kind: record
date: 2026-12-20
status: current
---

# The decision rules come from toki, the section is short, and `toki setup` offers a skill

**Date:** 2026-12-20 · **Status:** merged into `main` (PR #101); the user's merge answer
accepted
[ADR-0042](../../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md);
the tag and release of 0.9.0 follow it.

`toki setup` wrote a 111-line section into a repository's `CLAUDE.md` or `AGENTS.md`, and
every coding session loaded all of it, though about 85 of those lines (what a finding's
lines mean, the reuse/extract/keep rules and the history question, families, the two `toki
answer` forms) matter only once a check prints a finding. They were the part that grew with
each trial, and a repository's copy fell behind the installed toki. On 2026-12-19 the user
asked whether a skill should replace the section; a skill alone would not do (a session
opens a skill only when it decides to, `AGENTS.md` readers have none, and a copied skill
goes stale as the section does). On 2026-12-20 they chose a short section, rules printed by
the tool, and a thin skill, and a working check on public cases in place of a formal trial.
The work ran as one autopilot effort of six sessions (S0 to S5), all on one branch.

How it works now: [ADR-0042](../../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)
and the [pipeline reference](../../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy)
(`toki check`'s output, `toki setup`, `toki instructions`); the user's view in
[Check a diff](../../guides/checking-a-diff.md#add-the-check-to-a-repository). This record
holds what was built, in what order, and what was decided on the way.

## What was built

All on `feat/toki-rules-from-the-tool`, cut from `main` at `e2c7ad9`: one commit for the
effort (`ce301d8`), the 0.9.0 bump (`9923335`), and the fixes from PR #101's review.

| Session | What |
|---|---|
| S0 | Analysis (three read-only agents), the effort's spec (criteria A1 to A10), plan and questions |
| S1 | [ADR-0042](../../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md): three shipped texts, the section says when, the rules come from the tool, the skill holds no rule, the files toki reads and writes in a repository restated with the skill, a working check before release; ADR-0035 (decision 6) and ADR-0039 (decisions 8 and 9, and the invariant on written files) superseded in part; the decisions index and its rule 1 |
| S2 | `src/toki/instructions.md` cut from 112 lines to 21; the rules moved to `src/toki/deciding.md` (87 lines), only the opening reworded; `files.decision_rules_text()`; `toki check`'s text ends with the rules after "Run saved in" when it shows a finding, in place of `commands.RECORD` (the two `toki answer` forms), which went; `toki instructions --decide`; this repository's `CLAUDE.md` takes the short section |
| S3 | `src/toki/skill.md` (21 lines, no rule, no harness named); `files.skill_text()` and `files.SKILL_FILE` (`.claude/skills/toki-check/SKILL.md`); `setup_plan` plans the skill as a third file with `CLAUDE.md` only; setup actions `rewrite` and `current` for a file toki owns whole; `--no-skill`; this repository takes its own skill |
| S4 | The [working check](../../../experiments/logs/2026-12-20-phase1-rules-working-check.md): eight headless Claude sessions on the caller rerun's six public cases, with a new driver |
| S5 | The guides, `README.md` and the site; the backlog; this record |

Tests: `tests/test_cli.py` (the section's length and clauses, the rules' phrases, `--decide`,
no harness or path in any text), `tests/test_check.py` (the rules after a finding; none after
none, a failure, not checked, or in `--json`), `tests/test_setup.py` (an old long section
replaced in place by the short one; the skill planned, written, found current, replaced,
left out with `--no-skill` and never offered with `AGENTS.md`), `tests/test_wheel.py` (the
installed `toki instructions`, `--decide` and skill equal the shipped files).

## Decisions taken along the way

- **`toki instructions --decide` prints the rules alone, and they live in
  `src/toki/deciding.md`** (D2, taken as recommended under autopilot). An option keeps
  ADR-0039's list of commands; a new command `toki rules` was the other choice.
- **The rules print after every check that shows a finding** (D3, as recommended). toki keeps
  no session state, and a later check may be read by a context that has lost the first; about
  90 lines once or twice a session is far less than 111 in every one. No option turns them
  off.
- **The skill goes to `.claude/skills/toki-check/SKILL.md`, offered only with `CLAUDE.md`**
  (D4, as recommended), after its own yes; `--yes` writes it, `--no-skill` leaves it out. The
  file is toki's whole, so any other text there is replaced.
- **This repository takes its own skill** (D6, as recommended), so its sessions use what it
  ships.
- **ADR-0042 adds three rules to the four ADR-0035 kept**: read each side's history before
  deciding and say what could not be verified; record each decision with `toki answer
  --agent`, and only the user's words with `toki answer`; list every finding in the report
  and ask. The long section held them without an ADR.
- **The working check ran on the user's subscription through the `claude` command line**,
  never an API key, on clones of hono and redis-py, logged as a short experiment entry (D5,
  the user's answers). The backlog entry on drivers that run the `claude` CLI outside
  `experiments/claude_cli.py` stays open, with this fourth use noted, rather than a new ADR
  on ADR-0034, decision 6, in this effort.

## What the working check found

[A8 holds](../../../experiments/logs/2026-12-20-phase1-rules-working-check.md#decision).
With the section and the skill, all six sessions ran `toki check` though the prompt named
neither toki nor `CLAUDE.md`, each through the skill, and all six recorded an agent decision
for every finding shown (89 of 89) and listed every finding in their report. With the
section alone (E1 and K1, the path an `AGENTS.md` reader takes), both did the same (15 of
15). Every session ran `git log -L` (1 to 4 times), which the first use without the judge
had not. No session needed `toki instructions --decide`: the rules came with the check each
time. On the known copies, decisions matched the maintainers' on E2, E3, E4 and K2; K1
extracted a part of the sync and async mirror again, under ADR-0028's part rule, which this
change does not touch. Eight sessions, no re-run, $7.83 as the CLI reports it (not billed).

## Changes from the plan

- **The check's collector changed after two sessions.** A background `toki check`'s output
  reaches the session in a notification that the `stream-json` transcript does not hold, so
  the collector as hashed found no rules in SK-E2's transcript. It was changed to read the
  background tasks' output files before SK-E3 ran, and its new hash appended to
  `head.sha256`; no session ran again.
- **The driver gave the sessions `Skill`** beside `Read`, `Glob`, `Grep` and `Bash`, so the
  skill could run, and kept the user's own settings, plugins, hooks and MCP servers out of
  them (the caller rerun's sessions had them).
- **The deny list stopped every session from running tests**: a deny list by command prefix
  denies a compound command whole. Each report said so and asked.

## PR #101's review

The review found that a file that was not UTF-8 text stopped `toki setup` with a traceback: a skill like that is now replaced, and an instruction file
like that is reported as one toki cannot read, with nothing written. A test now keeps this
repository's section and skill equal to the shipped texts, and the run files no longer name
the home folder in its dashed form. The review also raised that setup writes the skill
through a symbolic link, which may point outside the repository. That is left as it is: a
link is the repository owner's choice, toki writes through it as git and editors do, and
ADR-0042 names the paths toki writes, not where links lead. A guard against links was built
and taken out, on the user's word that this is not toki's call to make.

## What is left

- The tag and release of 0.9.0, on the user's yes; the release notes name the three new
  `toki setup --json` `files[].action` values, `rewrite` and `current`
  (caller-facing before 1.0, ADR-0039, decision 11), and say to run `toki
  setup` in each repository ([upgrading](../../guides/upgrading-toki.md#across-the-decision-rules-from-the-tool)).
- `toki status` says nothing of a stale section or skill —
  [backlog entry](../../backlog.md#toki-status-does-not-say-when-a-repositorys-toki-section-or-skill-is-out-of-date)
- Only Claude has followed the section and the printed rules —
  [backlog entry](../../backlog.md#only-claude-sessions-have-followed-tokis-section-and-printed-rules)
- Trial drivers that run the `claude` CLI outside `claude_cli.py`, and what this check's
  driver fixed and found —
  [backlog entry](../../backlog.md#trial-drivers-run-the-claude-cli-outside-claude_clipy)
- The printed rules on real work in the trial repository —
  [backlog entry](../../backlog.md#run-the-installed-toki-check-end-to-end-in-the-trial-repository)
- A session that leaves its findings out of its report —
  [backlog entry](../../backlog.md#a-session-can-leave-its-findings-out-of-the-report)
- The rules kept in step with `toki check`'s output by hand —
  [backlog entry](../../backlog.md#the-decision-rules-are-kept-in-step-with-toki-check-by-hand)
