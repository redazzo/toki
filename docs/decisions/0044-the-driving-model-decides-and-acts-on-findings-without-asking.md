---
kind: decision
date: 2026-12-26
status: current
---

# ADR-0044: The driving model decides each finding and acts on it without asking, and its report lists only what it changed or would change

- **Status:** Accepted (2026-12-26), on the user's decision that day: the user no longer
  reviews each potential copy, no yes is needed before a code change made for a finding, and
  what to do is up to the driving model.
- **Date:** 2026-12-26
- **Supersedes:**
  [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md), decisions 4, 5,
  8 and 9, and its invariants that no finding, part or family leads to a change without the
  user's yes and that nothing lets an agent act alone.
  [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
  decision 4, and its invariant that nothing in a sweep report lets an agent act without the
  user.
  [ADR-0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md), decision 5,
  and its invariant that no audit lets an agent act on a finding without the user.
  [ADR-0042](./0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md),
  decisions 2, 4 and 5, and in decision 1 the rules that wording must keep: they are now
  this ADR's decisions 1 to 6.
  The decision map below says where each went.
- **Builds on:** ADR-0035, decisions 1 to 3 (toki judges nothing; a finding states facts) and
  7 (toki computes no families); ADR-0041, decisions 1 to 4 (how an audit is made, and that
  it clears nothing); ADR-0042, decisions 1 (the three shipped texts, each owning its
  wording) and 3 (the rules printed after the findings).

## Context

Until this ADR a session listed every finding in its report, asked the user of each whether
it was a real copy, and changed nothing for a finding without the user's yes. Most cosine
findings are not copies, so most of that reading ends in "keep both", and one branch's check
can show dozens. The question cost the user the most where it was worth the least.

The yes was also the only thing between a finding and a change. The spec held agents acting
alone back to its phase 3, behind 90% audited precision (N1), coverage data (F13) and a rule
in its own ADR. This is that rule. The user took the decision without the audit: no sample
of agents' decisions has been audited, and coverage data does not exist.

## Decision

In the context of findings that a coding agent decides with the repository at hand, facing a
review by the user of every one, most of them not copies, we decided for **the driving model
deciding each finding and making the change it calls for on its own judgement, with a report
of what it changed or would change** (and against keeping the yes for changes only, or
waiting for the phase 3 audit) to achieve a check that costs the user no reading unless
something came of it, accepting that a wrong merge or a wrong keep is found later, by tests,
review or an audit, and not by a question.

*The driving model* is the caller: the coding agent that ran the check.

1. **The driving model decides each finding and acts on it.** Every finding is shown to it;
   there is no shown rule and no delivery rule, and a proven pair is shown like any other. It
   decides each finding on its pair: `reuse` (call the existing code), `extract` (move one
   implementation where both can use it) or `keep` (keep both). Keep is the default. It may
   choose `reuse` or `extract` only when both of two conditions hold, with evidence (file and
   line): (1) the two pieces implement the same rule or behaviour, so changing one and
   forgetting the other would make the program wrong or inconsistent, and it names that
   failure; and (2) both sides can import the shared code. Saving lines or tidiness is not
   enough. Whether to make the change, when, and whether to ask anyone first are its own
   judgement. toki asks for no one's yes.
2. **A shared part or a family is decided the same way.** When the two pieces do different
   jobs but a part of each does the same one, the model may extract that part, when the two
   conditions hold for the part; common boilerplate that has never drifted stays. After
   deciding each finding on its pair, it may make one abstraction for a family of copies the
   findings point at, when the two conditions hold for every member. It lists the members,
   says from each one's history whether one was changed without the others, and says which it
   did not read. Members that do one job in different ways are siblings, not copies, and are
   left out. Keeping the copies is the default.
3. **toki lifts only its own limit.** The user's instructions and the repository's own rules
   on changes, tests, commits and merges hold for a change made for a finding as for any
   other. After such a change the model runs the tests that cover what it touched, undoes
   the change if it cannot make them pass, and says so when no test covers it.
4. **What is recorded and reported.** The model reads each side's history (`git log -L` at
   the base commit) before it decides, says what it could not verify, and records every
   decision with `toki answer --agent`. Its report lists each finding it changed code for and
   each `reuse` or `extract` it chose and did not make, with evidence, and gives the number
   kept. It does not ask the user to go through the findings. A person may still answer any
   finding with `toki answer`; only what they said is recorded as theirs, and nothing waits
   for it or prompts for it.
5. **What the section says.** It keeps the heading `## Duplicate check (toki)`, so a later
   `toki setup` finds and replaces it. It says: on every branch that changes code, once the
   code is what is meant to be committed and before a commit is proposed, run `toki check`;
   the check only reports, and is never a reason to commit or to treat the branch as blocked
   or cleared; when toki is not installed, or the check failed or did not check, say so and
   go on; follow the rules printed after the findings; when a check prints findings and no
   rules, get them with `toki instructions --decide`, and when that fails, say that the
   installed toki is older than the section; the model decides and acts, and reports as
   decision 4 says. It holds none of the decision rules beyond those.
6. **What the skill says.** It says when it applies and points at the check: start `toki
   check`, follow the rules it prints, record each decision, report as decision 4 says. It
   holds no decision rule and names no harness, and it never replaces the section.

   The three texts may be reworded without a new ADR while they keep decisions 1 to 6.
   Dropping or loosening one of those rules needs a new ADR.
7. **The sweep's groups are decided the same way.** A person or a coding session reads the
   sweep's report and decides each group with the repository at hand, as decisions 1 to 3 say.
   The sweep writes only its report: nothing to the suppression list (F10), which stays the
   check's, and nothing else in the repository.
8. **Precision rests on proofs and the model's decisions, and an audit measures them after
   the fact.** A proof is a fact; a cosine finding says only that two pieces look alike. The
   model decides by decision 1's conditions, and no person stands between its decision and a
   change. N1's targets are measured on its decisions by an audit of a sample (ADR-0041), and
   are no condition of acting. An audit that misses them is a reason to change the rules, or
   this ADR.

### Alternatives considered

- **Stop the review of each finding, but keep the yes before a change.** It was recommended
  as the smaller step. The user chose to leave the change to the model too.
- **Wait for phase 3's conditions.** No date is in sight for coverage data or an audit, and
  the user reads every finding until then.
- **Let the config say whether a yes is needed.** A second mode to document and test, for a
  rule a repository can write in its own instruction file, which decision 3 honours.

## Consequences

- **Positive:** a check that finds nothing worth changing costs the user one line. A copy
  that has drifted can be fixed in the session that found it.
- **Departs from two principles.** [The principles](../principles.md) say that the tool
  earns trust before autonomy, advising until its precision is measured, and that the final
  say rests with whoever bears the result. Here agents act before any audit, and the final
  say on a finding is the model's. The reason is the user's choice above: the review cost
  more than it returned. toki itself still only advises.
- **Negative / accepted trade-offs:** agents change code on a judgement nobody has audited:
  in one trial an agent merged a sync and async pair the repository kept mirrored on purpose.
  A wrong keep is seen only by an audit or in the saved run. The user's answers, the only
  false-positive figure `toki history` has, will be few, and it does not yet count the
  agents' own decisions or changes (backlog). A repository keeps the old section, which asks
  for the user's yes, until `toki setup` runs there again.
- **Invariants this protects:** toki itself changes no code and marks no finding as safe;
  keep is the default; a `reuse` or `extract` needs both conditions with evidence; every
  decision is recorded; every change made for a finding is in the report; the user's and the
  repository's own limits hold.

## Decision map

Every decision this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0035 d4 (every finding shown; `reuse`, `extract` or `keep` under two conditions; report every finding, ask, change nothing without the user's yes) | d1 and d4; the list of every finding, the question and the yes are dropped |
| ADR-0035 d5 (a shared part, or one abstraction for a family, with the user's yes) | d2; the yes is dropped |
| ADR-0035 d8 (no agent acts alone; phase 3 needs a new rule in its own ADR) | dropped: d1 is that rule. That nothing in toki marks a finding as safe is this ADR's invariant |
| ADR-0035 d9 (precision rests on proofs, the caller's decisions and the user's yes; N1 measured by audit) | d8, without the yes |
| ADR-0035 invariants (no change without the user's yes; no agent acts alone) | dropped; its other invariants stay |
| ADR-0037 d4 (the reader decides each group with the user's yes; the sweep writes only its report) | d7, without the yes |
| ADR-0037 invariant (nothing in a sweep report lets an agent act without the user) | dropped; its other invariants stay |
| ADR-0041 d5 (a panel's audit is enough for phase 3's audit; an audit alone lets no agent act) | d8: no audit is a condition of acting. A panel's audit counts wherever one is asked for (ADR-0041 d1) |
| ADR-0041 invariant (no audit lets an agent act on a finding without the user) | dropped: no audit is needed (d8); its other invariants stay |
| ADR-0042 d1, in part (a text may be reworded while it keeps the rules of that ADR's decisions 2 to 5; loosening one needs a new ADR) | after d6, with the rules of this ADR's decisions 1 to 6; the rest of d1 stays |
| ADR-0042 d2 (what the section says) | d5 |
| ADR-0042 d4 (the rules the decision rules keep; the three added on history, recording and reporting) | d1, d2 and d4 |
| ADR-0042 d5 (the skill holds no rule) | d6 |

## References

- `src/toki/deciding.md`, `src/toki/instructions.md` and `src/toki/skill.md`: the wording.
- [The spec](../specifications/toki-diff-driven-similar-function-detection.md): N1, F13,
  "Who decides", the guardrails and the rollout.
