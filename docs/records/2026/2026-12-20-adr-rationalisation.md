---
kind: record
date: 2026-12-20
status: current
---

# The ADRs in force rationalised: fourteen replaced by nine

**Date:** 2026-12-20 · **Status:** open, in [pull request #100](https://github.com/redazzo/toki/pull/100) on branch
`docs/adr-rationalisation`, with the version bump to 0.8.0; not yet merged.

The user asked for the ADRs to be rationalised: find the ones that are too restrictive, in
tension with each other or contradictory, and recommend an updated set. Fourteen ADRs were in
force, many amended or superseded in part, so a reader had to chase a rule through several
of them (where code may go ran from ADR-0014 to ADR-0005, 0030, 0031 and 0032), and some
said things that were no longer true. The user approved the recommendation and autopilot in
one answer: "Yes, on autopilot. I'll check in the morning."

How it works now: the nine ADRs in force, listed in the
[decisions index](../../decisions/README.md), and the index's rules for writing and
superseding ADRs. Each new ADR carries a decision map: every decision of the ADRs it
supersedes, and where that decision went. This record holds what was found, what was
written, and what was decided on the way.

## What was found

The analysis read the fourteen ADRs against the code, the spec and the principles, and found
nineteen problems.

- **Contradictions: text in force that was false.** ADR-0002 and ADR-0014 said code leaves
  only through the package's adapters, or through Voyage from public targets only, while
  `experiments/llm.py` sent code and ADR-0032 let a config send any repository's code to any
  host it names. ADR-0027 decision 20 still said "Voyage, for public targets only". ADR-0018
  listed two target-repository files as the only ones toki reads, when it reads and writes
  several more. ADR-0022 said the embedder identity was not in `Config`, which its own
  amendment and ADR-0032 had made untrue. ADR-0001 still named the removed `Judge` port and
  one composition root. ADR-0027 decision 12 held the sweep's report as leads "until 100
  findings are audited", which ADR-0029 did and still called it leads. ADR-0027 decision 5
  said no finding is acted on without the user, while ADR-0029's consequences said a panel
  audit may let agents act alone. ADR-0021 left the hidden `review` command for a decision
  that never came. Judge wording survived in decisions still in force.
- **Tensions.** Egress was strictest where it mattered least: a script run by hand needed
  two conditions only its runner could check, while the shipped tool sent code wherever a
  config named, with only a report, departing from the principle "No new exposure" without
  saying so. Precision rested on Claude auditing Claude, with no ADR stating the chain.
  "No backward compatibility" rested on "toki is new", with toki public at v0.7.1. Ports
  were a rule with six unstated exceptions.
- **Too restrictive.** Tuned values (the 0.70 cut; runs of 4, a floor of 30 nodes, a cap of
  3; 5 commits kept) and the instruction text's wording were frozen as decisions, so a new
  config or a reworded instruction would contradict an ADR. The audit panel's model floor
  needed a ruling for each new model. The process itself ("never edited", a third amendment
  restates the whole) made ADRs churn: 32 in a month, 18 superseded, ADR-0027 316 lines
  long, and changes slipping in as "Builds on".

About 600 citations of the fourteen ADRs sat in live code and docs.

## What was built

The effort ran as a multi-session effort under autopilot, all on the one branch, uncommitted
until its end.

| Step | What |
|---|---|
| S1 | Process rules in the [decisions index](../../decisions/README.md): partial supersession (a Status line naming every ADR that takes a part; the row stays in force until the last part goes), an ADR holds no tuned value or instruction wording, a change to another ADR's decision goes on Supersedes or Amends (never "Builds on"), and a superseding ADR carries a decision map. [ADR-0033](../../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md), the architecture. |
| S2 | [ADR-0034](../../decisions/0034-code-goes-only-where-the-person-running-it-names.md), where code may go; [principles](../../principles.md): "No new exposure by default". The backlog entry asking for an ADR to supersede ADR-0014 closed. |
| S3 | [ADR-0035](../../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), findings and who decides; [ADR-0041](../../decisions/0041-precision-audits-by-a-person-or-an-agent-panel.md), precision audits. |
| S4 | [ADR-0036](../../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), hash proof and no statement windows; the configuration and pipeline references gained the logs that chose the run length, floor and cap. |
| S5 | [ADR-0037](../../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md), the sweep; [ADR-0038](../../decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md), the module map, shortened, its details left to the pipeline reference. |
| S6 | [ADR-0039](../../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), the command line, every file toki reads or writes in a target repository, the name, and compatibility. |
| S7 | [ADR-0040](../../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), index builds, the vector cache and one definition of the embedder identity. The configuration reference's hosted label corrected. The in-force index now holds 0033–0041 only. |
| S8 | The nine read as one set: stale "in force until" wording re-pointed to the new ADRs, later ADRs linked, every decision of the fourteen old ADRs mapped to exactly one place (checked by script), two contradictions between new ADRs fixed. |
| S9 | The hidden `review` command removed from `src/toki/cli.py` (`REVIEW_REPLACED`, its dispatch and parser, and the `command` helper's cases only it used); `toki review` is now an unknown command, exit 2. |
| S10 | Citations of the old ADRs in about 79 files of code, tests, `scripts/check`, `pyproject.toml` and `experiments/` re-pointed by the decision maps; a user message's ADR citation dropped. At the review, `experiments/sweep.py`'s ADR gate, unreachable, was removed. |
| S11 | Citations in the live docs re-pointed (CLAUDE.md's overview and Architecture, README.md, the definition of done, five guides, three references, the spec, the backlog and its detail docs); lapsed rules reworded rather than re-pointed. |
| Close-out | This record; three backlog entries. |

Tests: `tests/test_check.py::test_review_is_an_unknown_command` checks that `toki review`
exits 2 as an unknown command; `tests/test_messages.py` no longer lists `REVIEW_REPLACED`.

### The nine ADRs, and what each replaced

| New ADR | Subject | Supersedes |
|---|---|---|
| 0033 | Chains of filters, ports, two composition roots; an adapter module needs no port when no stage calls it | ADR-0001 whole; ADR-0002 decisions 1–2; ADR-0021 decisions 3, 6 |
| 0034 | One rule for every route: code goes only where the person running toki or an experiment named, and whatever sends it says where first; toki's tree holds no private data | ADR-0014 whole; ADR-0002 decision 3; ADR-0021 decision 10; ADR-0027 decisions 13, 20, 21; ADR-0029 decision 2; ADR-0032 decisions 1, 2, 5 |
| 0035 | Findings are facts; toki computes no families; the caller decides each finding with the user's yes; the cut is a setting; the wording is the instruction text's | ADR-0026 and ADR-0028 whole; ADR-0027 decisions 1–7 and its 2026-12-18 amendment |
| 0036 | Hash proof; units only, no statement windows; run length, floor and cap named as settings | ADR-0016 and ADR-0017 whole, with their amendments |
| 0037 | The report-only sweep | ADR-0027 decisions 8–12 |
| 0038 | The module map | ADR-0027 decisions 14–19 |
| 0039 | The command line, the home, the repository's files, the name, compatibility | ADR-0021 decisions 1, 2, 4, 5, 7–9 and both amendments; ADR-0023 and ADR-0018 whole |
| 0040 | Index builds, the vector cache, the embedder identity | ADR-0022 whole, with its amendment; ADR-0032 decisions 3, 4 |
| 0041 | Precision audits by a person, an agent panel or both | ADR-0029 decisions 1, 3, 4 and its consequences' rulings |

All fourteen old ADRs are now superseded; each Status line names every ADR that took a part.
Each new ADR's own decision map says where every old decision went: restated, `lapsed`
(the judge's decisions, chiefly), or moved to the doc that owns it. The judge's leftovers in
the old decisions lapsed with it.

## Decisions taken along the way

Questions D0–D5 were put to the user, who said yes to each recommendation in one answer.
The others were not asked under autopilot and are marked **assumed**: the user should
check them.

- **D0. Fourteen ADRs into nine, on autopilot.** The user's yes.
- **D1. One egress rule for every route, the principle reworded to "No new exposure by
  default"**, rather than two rules with the asymmetry stated once. The user's yes.
- **D2. Tuned values and instruction wording out of ADRs**, into the configuration and
  pipeline references (each value with the experiment log that chose it) and
  `src/toki/instructions.md`; the ADRs name the settings and keep the invariants. The
  user's yes.
- **D3. Remove the hidden `review` in the next release**, as a session of this effort; the
  version bump is the user's at merge. The user's yes; they chose 0.8.0, a commit of its own.
- **D4. Compatibility: none before 1.0**, stated once in ADR-0039 decision 11. The user's
  yes.
- **D5. The audit panel's model floor: the most capable generally available model when the
  audit runs, recorded by id**, not a named model and a ruling per later one. The user's
  yes.
- **D6 (assumed). The nine ADRs are Accepted**, dated 2026-12-20, on the plan's approval,
  with the merge answer as the acceptance (ADR-0021's precedent), so that the old ADRs'
  Status lines are true when merged. The alternative was Proposed until the user reads
  each.
- **D7 (assumed). Records and experiment logs keep their citations of old ADRs**: they
  are history. So do citations that date an event ("since ADR-0027").
- **D8 (assumed). The principle was reworded in place**, as `docs/principles.md` allows
  once the user has agreed, under D1's yes.
- **D9 (assumed). Code comments that cite old ADRs were re-pointed**, about 79 files of
  comment-only edits, so a reader of the code lands on the decision in force.
- **D10. Autopilot on, on the branch `docs/adr-rationalisation`.** The user's yes (D0).
- **ADR-0002 stayed in force in part for one session.** The plan had ADR-0033 supersede it
  whole; its decision 3 (egress) went to ADR-0034 in the next session.
- **Files whose hash an experiment log records keep their old citations**
  (`src/toki/configs/v1.toml`–`v4.toml`, `v6.toml`, four experiment configs, and three
  source files: `experiments/instructed_embedder.py`, `src/toki/adapters/hf_embedder.py` and
  `src/toki/model/paths.py`), so the logged SHA-256s still match. The three source files were
  re-pointed at first and put back after the pull request's review found their hashes no
  longer matched; a check of every file the branch changes against every SHA-256 in
  `experiments/` and `docs/` then found no other. The seven configs changed had no recorded
  hash.

### Changes to code

- **The hidden `review` removed** (S9, D3). A command line naming `toki review` now gets
  argparse's error and exit 2, where 0.7.1 printed what replaced it. The upgrading guide
  says so.
- **`experiments/sweep.py`'s ADR gate removed.** `private_root` refused a private run that
  sends code unless ADR-0014's Status line said "Accepted". S10 pointed it at ADR-0034; the
  review then found no caller passes `sends=True` (the sweep and `instruction_check.py` send
  nothing; `sweep_prompt.py` sends through `llm.py` and never called it), so the gate could
  not fire. It is removed with its `sends` parameter: a private run needs `--repo`, which
  names the target (ADR-0034, decision 7).
- **A user message's ADR citation dropped.** The warning for judge keys a config still sets
  (`commands.ignored_keys_warning`) ended "(ADR-0027)", against ADR-0039 decision 1:
  messages carry no decision number.

## For the user to check

Each of these changes, or adds to, what an old ADR or a ruling said. Each is within the
recommendation the user approved, but none was put to the user on its own.

- **ADR-0041 decision 5 narrows ADR-0029's consequence that the user ruled on
  2026-12-17**: that a panel's audit may let agents act without the user. As first
  written, decision 5 made an audit necessary for phase 3 and never enough on its own. The
  pull request's review asked the user to confirm it; the user ruled (2026-12-20) that a
  panel's audit is sufficient, with no person reading the sample, and that the high-risk
  items it judges right are reported for a person to read. Asked which they meant, they
  chose that the panel replaces a person's audit while phase 3 still needs its own ADR, and
  that the report lists the panel's high-risk "right" verdicts. Decisions 2 and 5 were
  revised before merge to say so, and the spec's N1 and phase 3 with them. An agent still
  acts alone only under a new ADR, which settles the contradiction between ADR-0027
  decision 5 and ADR-0029. What counts as high risk is left to each panel's written
  definitions, with every `extract` decision at the least: that floor is this effort's
  reading, not the user's words.
- **ADR-0034 decision 7 turns the two conditions for an experiment sending a non-public
  repository's code into guidance**, under D1's one rule for every route: the one place the
  effort loosens a rule rather than restating it. The pull request's review asked the user
  to confirm it; the user confirmed it (2026-12-20).
- **ADR-0036 decision 12 adds a rule**: a new run length (`RUN_LENGTH`, a code constant)
  bumps the index format number (`INDEX_FORMAT`), drawn from ADR-0022 decision 4.
- **ADR-0034 decision 1 names the audit panel's model as a route**, beside the hosted
  embedder and the experiment script, said where by the panel's record of each judge's model
  id. Decision 7 already let a panel send code; decision 1 had not listed it (fixed in S8).
- **ADR-0039 decision 9 names the snapshot objects in the target's `.git`.** `toki check`
  writes unreferenced git objects for its snapshot commit there; no ADR had said so.
- **ADR-0040 decision 1 states the hosted identity as the code has it.** Neither old ADR
  matched the code: any model at Voyage's address is labelled `voyage` and carries its
  token limit. The configuration reference said the label was the address's host; it is
  corrected.
- **Smaller statements of the code as built**: ADR-0038 decision 5 says the sweep does not
  read the module map, and that search ranks a hash pair by the fallback module
  (`module_of`) whatever the config's map; ADR-0038 names no manifest formats (ADR-0027
  decision 15 wrongly listed TOML) and says derivation covers JS and TS workspaces only;
  ADR-0037 decision 7 calls the roll-up a reading aid with no model; ADR-0035 says a proof's
  lines are in `matched_ranges`; ADR-0033 decision 7 says that `commands.py` builds no port
  is checked by review, as no contract checks it.

## What is left

- Merging the pull request, and the tag `v0.8.0`: the user's.
- Where the release notes from 1.0 live —
  [backlog entry](../../backlog.md#the-release-notes-adr-0039-names-have-no-home)
- The message test leaves out the ignored-keys warning —
  [backlog entry](../../backlog.md#the-message-test-does-not-cover-the-ignored-keys-warning)
- The store's refusal leaves out the suppression list —
  [backlog entry](../../backlog.md#the-stores-refusal-does-not-say-that-deleting-it-loses-the-suppression-list)
- Whether a trial driver's headless coding session on a public clone is a route under
  ADR-0034 (decision 6 says only `llm.py` sends code from `experiments/`): not settled, kept
  open in its existing entry, re-pointed to ADR-0034 —
  [backlog entry](../../backlog.md#trial-drivers-run-the-claude-cli-outside-claude_clipy)
