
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
family, but the rules below still judge the pair alone. The line numbers printed for a piece
your work touched, on either side, are from the tree when the run started; `(base 43-60)`
after them, with the file's old path if it was renamed, says where that piece is in the
commit on the `compared with` line. With nothing after them, they are its lines in that
commit too. `(all lines new)` means that commit does not have the piece there: it is new, or
was moved or wholly re-written. A `lines:` or `company:` line is never converted.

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
