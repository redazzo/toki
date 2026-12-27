---
kind: decision
date: 2026-12-27
status: current
---

# ADR-0045: `toki setup` may write a second skill, `toki`, for the commands other than the check, and neither skill holds a decision rule

- **Status:** Accepted (2026-12-27), on the user's yes that day to a general `toki` skill
  beside `toki-check`, and to this ADR.
- **Date:** 2026-12-27
- **Supersedes:**
  [ADR-0042](./0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md),
  what was left of decision 1 (the shipped texts and their owners), decision 6 with its
  amendment of 2026-12-20 (what `toki setup` writes), decision 7 (every file toki reads or
  writes in a repository) and its invariants on those files and on the skill: restated whole
  here as decisions 1, 4 and 5, with the second skill added. The decision map below says
  where each went.
- **Builds on:**
  ADR-0042, decision 3 (the decision rules are printed after a check's findings), and
  [ADR-0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md),
  decisions 1 to 3, 6 and 7 (the model decides and acts; what the `toki-check` skill says;
  a sweep's groups are decided the same way).

## Context

The `toki-check` skill covers one command at one moment: `toki check`, before a commit is
proposed. Nothing a coding session loads covers the rest. A session asked to look for
copies across a repository has `toki sweep --help` and the summary the sweep prints, and
neither says how to choose the folders, that the groups are leads and not proven problems,
how to decide a group, or how to declare a copy that is meant (`.toki/sweep.toml`). Those
steps are in this project's guide, which a session in another repository does not have. On
2026-12-27 a session swept this repository that way and worked them out by hand.

The user asked for a skill for toki as a whole. ADR-0042 lists the files `toki setup` may
write "and no others", so a second skill needs this ADR.

## Decision

In the context of coding sessions asked to do something with toki other than check a branch,
facing guidance that only this project's own docs hold, we decided for **a second skill,
`toki`, that names the command for each request and holds the steps of a sweep** (and
against widening `toki-check`, a skill for the sweep alone, or rules printed by the sweep)
to achieve sessions that sweep and set up a repository without this project's docs,
accepting a second file in a repository that can fall behind the tool.

1. **toki ships four texts, and each owns its wording.** They are package data, read
   through `adapters/files.py`:
   - **the section**, `src/toki/instructions.md`: what `toki setup` writes under
     `## Duplicate check (toki)`, and what plain `toki instructions` prints;
   - **the decision rules**, `src/toki/deciding.md`: how to decide and record each finding;
   - **the check's skill**, `src/toki/skill.md`, named `toki-check`;
   - **the general skill**, `src/toki/toki_skill.md`, named `toki`.

   The first three keep the rules of ADR-0044, decisions 1 to 6, and the fourth those of
   decisions 2 and 3 here. Within them each may be reworded without a new ADR; dropping or
   loosening one of those rules needs one.
2. **What the general skill says.** It names the command for each kind of request, and
   leaves each command's options to `--help`. It holds the steps of a sweep: the scope, the
   run, how to read the groups, how to decide them, declaring a deliberate copy, and the
   report. It has the session propose an entry of `.toki/sweep.toml` and write it only once
   the user agrees: an entry hides every pair between its paths from later sweeps, and that a
   copy is meant is the user's to say. ADR-0044's decision 7, which lets the session decide
   each group, does not reach that far. The skill leaves the check of a branch to `toki-check`, and its description says so, so
   that the two do not compete for one moment.
3. **It holds no decision rule, and names no harness.** For how to decide a group it points
   at `toki instructions --decide`, and says only what differs for a sweep's group: it has
   no finding id, so `toki answer` does not take it. The rules keep their one copy, the
   tool's.
4. **What `toki setup` writes.** `setup` finds the main branch and the source folders, then
   offers up to four files:
   - `.toki/config.toml`, extending the shipped config `--config` names, with the source
     folders it found and, when `--main` named the branch, that branch under
     `[repository]` (a branch found without `--main` is found again each time, so it is not
     saved). A `.toki/config.toml` already there is kept as it is.
   - a toki section for `CLAUDE.md` or `AGENTS.md`, holding the text plain `toki
     instructions` prints. It goes in the file `--instructions` names, else the one the
     repository has, else, with both, the one that holds a toki section; it asks which only
     when neither or both hold one, or when the repository has neither file, and that
     question only picks the file. A toki section already there is replaced in place, and a
     second is never added.
   - the two skills, `.claude/skills/toki-check/SKILL.md` and `.claude/skills/toki/SKILL.md`,
     when the instruction file is `CLAUDE.md` and `--no-skill` is not given; never when it
     is `AGENTS.md`. `--no-skill` leaves out both. The file at each path is toki's whole:
     one equal to the shipped text is left as it is, and any other is replaced.

   It writes each file only after its own yes, or with `--yes`. The question says whether
   it creates, adds to or replaces, and, for a replacement, that the edits made to what it
   replaces go. With no terminal and no `--yes` it writes nothing and prints what it would
   write. It never commits. It ends with `toki status`'s checks, made without `--main`, so
   they show what later commands meet.
5. **Every file toki reads or writes in a target repository.** These, and no others:
   - **Read from the working tree:** `.toki/config.toml` (ADR-0039, decisions 6 and 7), by
     every command but `answer` and `instructions`; `CLAUDE.md` and `AGENTS.md`, by `setup`
     only, to find a toki section; the two skills' files, by `setup` only, to compare each
     with the shipped one.
   - **Read at a commit, through git:** the repository's source files, which toki parses;
     `.toki/modules.toml` and the workspace manifests the module map is derived from, by
     `check` when its config's `module_map` setting asks for the repository's map
     ([ADR-0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md);
     the [pipeline reference](../reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests)
     lists the manifests); `.toki/sweep.toml`, by `sweep` only
     ([ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
     decision 5). toki never runs a file it reads.
   - **Written:** `.toki/config.toml`, the toki section of `CLAUDE.md` or `AGENTS.md`, and
     the two skills' files, by `setup` only, after a yes (decision 4): config and
     instructions, never data.
   - **Git:** toki reads the repository's refs and history. To check uncommitted work,
     `check` commits a snapshot of the working tree, built in a copy of the git index with
     no ref pointing at it, so only unreferenced objects are added to the object store; the
     repository's own index, working tree, refs and config are left as they are, and none of
     its hooks runs.

   Everything else toki writes goes under the home (ADR-0043). A new file toki reads or
   writes in a target repository changes this list, and so needs an ADR.

### Alternatives considered

- **One skill for everything, in place of `toki-check`.** The check's skill has to be opened
  at one moment on every branch that changes code. A description that also covers sweeps and
  setup is a weaker match for that moment, and the renamed file would leave the old one
  behind in every repository already set up.
- **A skill for the sweep alone.** The sweep holds most of the text either way, and a
  session asked "is toki set up here?" would still have nothing.
- **The sweep prints how to decide its groups, as the check does.** It would reach
  `AGENTS.md` readers too, and stay current. But the steps before a sweep (the folders, the
  deliberate copies) come too late in its output, and a person reads the summary as well.
  It can still be added; it would not replace this skill.
- **An option for each skill.** `--no-skill` for both is enough: on a terminal each file
  gets its own question.

## Consequences

- **Positive:** a Claude Code session in any repository set up with `CLAUDE.md` can choose
  the command, run a sweep and decide its groups without this project's docs. The check's
  skill, and the moment it is opened, do not change.
- **Negative / accepted trade-offs:** a repository gets one more file, which can fall behind
  the tool; `toki status` says nothing of it (backlog). A repository set up before gets it
  only when `toki setup` runs again. A repository's own skill named `toki` would be replaced
  by `--yes`; without it, the question says so first. How often a session opens the skill,
  and whether it then sweeps better, is not measured (backlog).
- **Invariants this protects:** toki reads in a target repository only the files decision 5
  lists, and writes only `.toki/config.toml`, the toki section of `CLAUDE.md` or `AGENTS.md`
  and the two skills' files, by `setup` after a yes, never committing; the decision rules
  have one copy, the tool's; neither skill holds a decision rule.

## Decision map

Every decision this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0042 d1, the part left by ADR-0044 (three shipped texts, each owning its wording) | d1, with the fourth |
| ADR-0042 d6 and its amendment of 2026-12-20 (what `setup` writes; which file gets the section; each file's own yes) | d4, with the second skill |
| ADR-0042 d7 (every file toki reads or writes in a target repository) | d5, with the second skill |
| ADR-0042 invariants (the files read and written; the skill holds no rule) | this ADR's invariants; its others stay |

ADR-0042's decisions 3 and 8 stay in force there, and ADR-0044's decision 6 still says what
the `toki-check` skill holds.

## References

- `src/toki/toki_skill.md` and `src/toki/skill.md`: the two skills.
- `src/toki/adapters/files.py` (the skills and their paths), `src/toki/commands.py`
  (`setup_plan`), `src/toki/cli.py` (`toki setup`).
- [Run a sweep](../guides/running-a-sweep.md): the same steps, for a person.
