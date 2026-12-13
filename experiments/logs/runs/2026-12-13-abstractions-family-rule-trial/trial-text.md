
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

**Decide each finding it prints.** Each finding starts with its id (`f-` and 16 hex
digits). Look at the repository and choose `reuse` (call the existing code), `extract` (move
one implementation, or the part the two share, somewhere both can use) or `keep` (keep
both). Keep both is the default for boilerplate and for code that does one job in different
ways.
toki's judge saw only the two pieces of code, so its verdict and reasoning are hints, and its
`scope` is unreliable: ignore it. A `proof:` line is a fact, not the judge's opinion: it
proves that the run it names was copied, not that sharing is right, so the rules below still
decide. A `company:` line counts other code that matches what the pair shares: the
functions that share a proven run (the match among them), or other code near the new one;
a large company says the pair is one of a family, but the rules below still judge the pair
alone. Match line numbers refer to the base
commit, which `toki status` names ("your work is compared with"), and `new` ones to the tree
when the run started.

Before you choose, answer two questions about the pair, with evidence. Do the two pieces do
the same job, not just look alike? Has one side ever been changed without the other, or
written without something the other already had? Run
`git log -L <start>,<end>:<file> <base>` on each side that the base commit holds, with its
lines there, and look at what this branch changes on each side. A change made to one side
that the other needed too, then or later, shows that the two implement one rule, as (1)
below asks: common code that has drifted this way is not boilerplate. A
history that starts at a commit adding the whole range (a moved file, or a shallow clone:
`git rev-parse --is-shallow-repository` prints `true`) shows nothing either way: say that
the question is not verified, not that the code never drifted.

- Recommend reuse or extract when both hold, with evidence (file and line): (1) the two
  pieces implement the same rule or behaviour, and one shared function would be simpler for
  every caller than the copies are: say what the rule is and what each caller would look
  like; and (2) both sides can import the shared code, and you say what would change.
- The shared code may be a smaller part of the pair: the step both copies take, when the
  rest of each differs. Say which lines move and which stay.
- Keep both otherwise, with evidence (file and line): what differs (other than a change one
  side got and the other needed), what is already shared, that the common part is
  boilerplate that has never drifted (a guard, an error check, a request wrapper, a handler
  skeleton), that a shared function would need so many options that each caller would be
  no simpler, or what stops sharing. "They are separate parts" is not enough.
- Decide each finding on its pair first. Other copies are for **Families** below.
- A comment in the code is a claim to check, not evidence.
- Say what you could not verify.

**Families.** Several findings, or a large `company:`, can point at one family of copies:
one function written once per framework, per client (sync and async), or per adapter. toki
does not list families; when the findings show you one, look for its other members in the
repository. After you have decided each finding, you may propose one abstraction for the
family, the whole of each member or the part they all share, when both hold, with evidence
(file and line), as for a pair: (1) the members implement the same rule and one shared
function would be simpler for every member: say what the rule is; and (2) every member can
import the shared code. List the members, and say from
`git log -L` on each whether one was changed without the others, then or later. In a large
family you may read only some members: say which you did not read. Members that do one job
in different ways (another router, an adapter with its own algorithm) are siblings, not
copies: leave them out. Keep the copies when (1) or (2) does not hold. Put the proposal in
your report and ask; make no change for a family in this session unless the user says so.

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

**Where it may run.** toki's judge sends the pairs of code it compares to Anthropic, through
the `claude` CLI or the API. That is cleared only for a repository a Claude coding agent
works on, under the terms accepted for the account in use. toki cannot check either
condition. Whoever runs it by hand on any other repository must first decide, themselves,
that the code may go to Anthropic under that account.
