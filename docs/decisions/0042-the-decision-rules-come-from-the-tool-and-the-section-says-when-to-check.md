---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0042: The decision rules come from toki after a check's findings, the section a repository holds says only when to check, and `toki setup` may write a skill that holds no rule

- **Status:** Superseded in part by [ADR-0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)
  (decisions 2, 4 and 5, and in decision 1 the rules the wording must keep; 2026-12-26) and
  [ADR-0045](./0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md) (the rest of
  decision 1, decisions 6 and 7, and the invariants on the files in a repository and on the
  skill; 2026-12-27); decisions 3 and 8 in force. Accepted (2026-12-20), on the user's yes to the effort's merge question.
  The user approved the effort's spec and plan that day and its decision D1
  (a thin skill is in scope; a working check on public cases replaces a formal trial); D2
  (`toki instructions --decide`, and the rules in `src/toki/deciding.md`) and D4 (the
  skill's path, offered with `CLAUDE.md` only) were taken as recommended under autopilot.
  Written under autopilot before any code moved; the user reads the text in the effort's
  report. Amended 2026-12-20 (decision 6: which file gets the section, and its own yes).
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 6 (the
  owner of the rules' wording, and the rules it keeps): restated here as decisions 1, 3
  and 4, with the owner moved and three rules added to the four it kept.
  [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
  decisions 8 and 9 and the part of its invariants on the files toki writes in a
  repository: restated whole here as decisions 6 and 7, with the skill added.
  The decision map below says where each went.
- **Builds on:**
  [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md), decisions 2, 4
  and 5 (a finding holds facts only; the caller decides each finding, and may propose a
  shared part or a family's abstraction, under two conditions, with the user's yes), and
  [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
  decisions 1 (the commands), 4 (the outcome first; one JSON document with `--json`) and 11
  (no compatibility before 1.0).

## Context

`toki setup` writes a section, `## Duplicate check (toki)`, into a repository's
`CLAUDE.md` or `AGENTS.md`, and every coding session there loads all of it. In release 0.8.0
the section is 111 lines. About 85 of them (what each line of a finding means, the
reuse/extract/keep rules and the history question, families, the two `toki answer` forms
and the report) matter only once a check prints a finding. They are the part that grows
with each trial, and the copy a repository holds falls behind the toki installed: nothing
tells the repository to run `toki setup` again.

Two accepted decisions fix the present shape. ADR-0035, decision 6, makes
`src/toki/instructions.md`, the text `toki setup` writes, the owner of how the caller is
told to decide findings, so the rules can reach a session only through the section.
ADR-0039, decisions 8 and 9, list the files `toki setup` writes and every file toki reads
or writes in a repository, "and no others"; a skill file is not among them.

On 2026-12-19 the user asked whether a skill should replace the section. A skill alone does
not do: a session runs a skill only when it decides to, while `toki check` must run on
every branch that changes code; `AGENTS.md` readers have no skills; and a skill copied into
a repository goes stale as the section does. On 2026-12-20 the user chose a short section,
the rules printed by the tool, and a thin skill that `toki setup` offers (D1).

## Decision

In the context of the text that tells a coding session to run `toki check` and how to
decide what it finds, facing a long section that every session loads though most of it
matters only after a finding, and whose copy in a repository falls behind the tool, we
decided for **a short section that says when to run the check, decision rules that toki
ships and prints after a check's findings, and an optional skill that holds no rule** (and
against a skill alone, the rules in the skill, a pointer line in place of the rules, or the
rules in `--json`) to achieve a section every session can afford to load and rules that
arrive, current, with the findings they govern, accepting that the rules are printed again
with every check that finds something.

### The three texts

1. **toki ships three texts, and each owns its wording.** They are package data, read
   through `adapters/files.py`:
   - **the section**, `src/toki/instructions.md`: what `toki setup` writes under
     `## Duplicate check (toki)`, and what plain `toki instructions` prints;
   - **the decision rules**, `src/toki/deciding.md`: what a finding's lines state, how to
     decide each finding, families, how to record each decision and the user's answer, and
     what the report holds;
   - **the skill**, `src/toki/skill.md`: the Claude Code skill file `toki setup` may write
     (decision 6).

   Each may be reworded without a new ADR while it keeps the rules decisions 2 to 5 set for
   it. Dropping or loosening one of those rules needs a new ADR.
2. **The section says when, not how.** It keeps the heading `## Duplicate check (toki)`, so
   a later `toki setup` finds and replaces it. It says: on every branch that changes code,
   once the code is what is meant to be committed and before a commit is proposed, run
   `toki check`; the check only reports, and is never a reason to commit or to treat the
   branch as blocked or cleared; when toki is not installed, or the check failed or did not
   check, say so and go on; follow the rules printed after the findings; when a check
   prints findings and no rules, get them with `toki instructions --decide`, and when that
   fails, say that the installed toki is older than the section; list every finding in the
   report; change nothing because of a finding without the user's yes. It holds none of the
   decision rules beyond those.
3. **The decision rules come from the tool.** When `toki check`'s text output shows at
   least one finding, it ends with the decision rules, after the findings and the line that
   names the saved run; the outcome stays the first line (ADR-0039, decision 4). A check
   that failed, did not check or found nothing prints no rules. `--json` carries no rules,
   and a finding gains no field (ADR-0035, decision 2). `toki instructions --decide` prints
   the rules alone, the same text; it is an option of a low-level command, so ADR-0039's
   list of commands (decision 1) stands.
4. **The rules the decision rules keep.** Keep is the default; `reuse`, `extract`, a shared
   part and a family each need the two conditions of ADR-0035, decision 4, with evidence;
   each finding is decided on its pair; nothing changes because of a finding without the
   user's yes. Three rules the instruction text held without an ADR are added: the caller
   reads each side's history (`git log -L` at the base commit) before it decides, and says
   what it could not verify; it records each decision with `toki answer --agent`, and only
   what the user said with `toki answer`; and it lists every finding in its report with its
   decision and evidence, and asks the user.
5. **The skill holds no rule.** It says when it applies (a branch changes code and a commit
   is about to be proposed) and points at the check: start `toki check`, follow the rules
   it prints, record each decision, list every finding, ask the user, change nothing
   without their yes. It holds no decision rule, so the rules have one copy, the tool's, and
   its text names no harness. It never replaces the section: the section still says when to
   run the check, for a session that does not open the skill and for an `AGENTS.md` reader.

### What `toki setup` writes, and the files in a repository

6. **What `toki setup` writes.** `setup` finds the main branch and the source folders, then
   offers up to three files:
   - `.toki/config.toml`, extending the shipped config `--config` names, with the source
     folders it found and, when `--main` named the branch, that branch under
     `[repository]` (a branch found without `--main` is found again each time, so it is not
     saved). A `.toki/config.toml` already there is kept as it is.
   - a toki section for `CLAUDE.md` or `AGENTS.md`, whichever the repository has (it asks
     when both or neither do), holding the text plain `toki instructions` prints. A second
     run replaces a toki section already there, in place, and never adds a second.
   - the skill, `.claude/skills/toki-check/SKILL.md`, holding the skill's text, when the
     instruction file is `CLAUDE.md` and `--no-skill` is not given; never when the
     instruction file is `AGENTS.md`. The file at that path is toki's whole: one equal to
     the shipped text is left as it is, and any other is replaced.

   It writes each file only after its own yes, or with `--yes`; with no terminal and no
   `--yes` it writes nothing and prints what it would write. It never commits. It ends with
   `toki status`'s checks, made without `--main`, so they show what later commands meet.
7. **Every file toki reads or writes in a target repository.** These, and no others:
   - **Read from the working tree:** `.toki/config.toml` (ADR-0039, decisions 6 and 7), by
     every command but `answer` and `instructions`; `CLAUDE.md` and `AGENTS.md`, by `setup`
     only, to find a toki section; `.claude/skills/toki-check/SKILL.md`, by `setup` only,
     to compare it with the shipped skill.
   - **Read at a commit, through git:** the repository's source files, which toki parses;
     `.toki/modules.toml` and the workspace manifests the module map is derived from, by
     `check` when its config's `module_map` setting asks for the repository's map
     ([ADR-0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md);
     the [pipeline reference](../reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests)
     lists the manifests); `.toki/sweep.toml`, by `sweep` only
     ([ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
     decision 5). toki never runs a file it reads.
   - **Written:** `.toki/config.toml`, the toki section of `CLAUDE.md` or `AGENTS.md`, and
     `.claude/skills/toki-check/SKILL.md`, by `setup` only, after a yes (decision 6):
     config and instructions, never data.
   - **Git:** toki reads the repository's refs and history. To check uncommitted work,
     `check` commits a snapshot of the working tree, built in a copy of the git index with
     no ref pointing at it, so only unreferenced objects are added to the object store; the
     repository's own index, working tree, refs and config are left as they are, and none of
     its hooks runs.

   Everything else toki writes goes under the home (ADR-0039, decision 2). A new file toki
   reads or writes in a target repository changes this list, and so needs an ADR.

### Evidence before release

8. **A working check before the release that ships this.** The release that first ships
   decisions 2 to 6 waits for a working check on public cases, logged as an experiment
   entry: headless Claude sessions, each in a clone set up by the built `toki setup`, given
   a task prompt that names neither toki nor the instruction file, some with the section
   and the skill and some with the section alone. What it counts and what passes are the
   entry's. If it does not pass, the release waits and the user decides. It is a working
   check, not a trial with arms: the wording follows what the earlier caller trials taught.

### Alternatives considered

- **A skill alone, in place of the section.** A session runs a skill only when it decides
  to, and the check must run on every branch that changes code; `AGENTS.md` readers have
  no skills; and the rules in a skill written into a repository go stale as the section
  does.
- **The rules in the skill.** Two copies of the rules, one of them in the repository, and
  none for an `AGENTS.md` reader.
- **A pointer line after the findings ("run `toki instructions --decide`") in place of the
  rules.** One more step a session may skip at the moment the rules matter, for a saving of
  the lines printed once or twice a session.
- **The rules in `--json`.** The JSON document is a caller-facing format of facts
  (ADR-0035, decision 2; ADR-0039, decision 11), read by scripts, and a session reads the
  text.
- **Keep the long section.** Every session pays for about 85 lines it needs only after a
  finding, and a repository's copy falls behind the tool until someone runs `toki setup`.

## Consequences

- **Positive:** the section every session loads is short. The rules ship with each release
  and reach any agent that reads the check's text, `AGENTS.md` readers included, with the
  findings they govern. A reworded rule reaches every repository with the next upgrade,
  without a new `toki setup`. Claude Code sessions get a skill that names the check.
- **Negative / accepted trade-offs:** the rules, about 90 lines, are printed with every
  check that finds something, and under v6 nearly every check does. A repository whose
  section is the old long one gets the rules twice until `toki setup` runs again. A
  repository with the new section and a teammate's older toki gets no rules after the
  findings, and the section tells the session to say so. The skill can fall behind the
  tool, as the section could, and `toki status` says nothing of either (backlog). The skill's
  path is Claude Code's. The rules decision 4 keeps are checked by a test of phrases and by
  review, not by a test of what agents do; the working check (decision 8) is the evidence
  that agents still decide findings when the rules come from the tool.
- **Invariants this protects:** toki reads in a target repository only the files
  decision 7 lists, and writes only `.toki/config.toml`, the toki section of `CLAUDE.md` or
  `AGENTS.md` and `.claude/skills/toki-check/SKILL.md`, by `setup` after a yes, never
  committing; plain `toki instructions` prints exactly the section `setup` writes; the
  decision rules have one copy, the tool's, and are never in `--json` or in a finding; the
  section always says when to run the check; the skill holds no rule.

## Decision map

Every decision this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0035 d6 (`src/toki/instructions.md`, which `toki setup` writes, owns how decisions 4 and 5 are put to the caller: the questions, the history it reads, how it records each answer; it may be reworded without a new ADR) | d1 and d3: the decision rules, `src/toki/deciding.md`, printed by `toki check` after its findings |
| ADR-0035 d6 (the rules the wording keeps: keep is the default; `reuse`, `extract`, a shared part and a family each need the two conditions with evidence; each finding decided on its pair; nothing changes without the user's yes; dropping or loosening one needs a new ADR) | d4, with three rules added, and d1 |
| ADR-0039 d8 (what `setup` writes: the config, the section holding what `toki instructions` prints; each after a yes or `--yes`; nothing written without a terminal; a config kept; a section replaced, never a second; never commits; the closing checks) | d6, with the skill added |
| ADR-0039 d9 (every file toki reads or writes in a target repository; a new one needs an ADR) | d7, with the skill added |
| ADR-0039 invariants (toki reads only decision 9's files, and writes only `.toki/config.toml` and the toki section, by `setup` after a yes, never committing) | this ADR's invariants |

ADR-0035's decisions 1 to 5 and 7 to 11, and ADR-0039's decisions 1 to 7, 10 and 11 and its
other invariants, stay in force in those files.

## References

- `src/toki/instructions.md`, `src/toki/deciding.md` and `src/toki/skill.md`: the three
  texts.
- [Pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy):
  the commands, `toki check`'s output and what `setup` writes, as built.
- `src/toki/cli.py` (`toki check`'s text, `toki instructions`, `toki setup`),
  `src/toki/commands.py` (`setup_plan`), `src/toki/adapters/files.py` (the texts' readers,
  `INSTRUCTION_FILES`, the skill's path).
- [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md): what a finding
  is and who decides it.

## Amendment, 2026-12-20

From the least-surprise effort, on the user's approval of its plan and of its decision D3,
with its decision D7 taken as recommended under autopilot, before any code moved. Decision
6 changes in which instruction file gets the section and in what its question asks; the
files it offers and what each holds do not.

- **The file that holds the section is used.** With both `CLAUDE.md` and `AGENTS.md`,
  `setup` uses the one that holds a toki section and asks no one which; it asks only when
  neither or both hold one. Decision 6's "(it asks when both or neither do)" reads so from
  here. It asked on every run, and naming the other file wrote a second section there
  beside the first. With only one of the two files, that one is used, and with neither it
  asks, as before; `--instructions` names the file and nothing is asked.
- **Picking the file is not the yes to write it.** The question that asks which file only
  picks it. Writing the section then gets its own yes, as decision 6's "only after its own
  yes" says of every file, and that question says whether it creates the file, adds the
  section, or replaces the section already there, and, for a replacement, that the edits
  made to that section go. The file named at the first question counted as the yes, so a
  replacement was written under a question that said it would add the section.
