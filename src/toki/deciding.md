**Decide each finding `toki check` prints.** The `compared with` line, under the one that
counts the findings, names the commit your work was compared with, where your branch left the
main branch (when it checked your branch), and the config. Each finding is a pair of
functions or blocks, and starts with its id (`f-` and 16 hex digits) and how toki found the
pair: `proof`, `cosine <score> (<model>)`, how alike that embedding model finds the two
(at most 1), or both. `new:` and `match:` name each side's file, lines and function, and a `lines:`
line, when there is one, the part that matched. toki judges nothing: a cosine says that two
sides look alike, not that one copies the other, and most cosine findings are not copies. A
`proof:` line is a fact: equal hashes of the normalised code prove that the run it names was
copied, verbatim or with names or literals changed, not that sharing is right, so the rules
below still decide. A `company:` line counts other code that matches what the pair shares:
the functions that share a proven run (the match among them), or other code near the new one;
a large company says the pair is one of a family, but the rules below still judge the pair
alone. Every line number printed is from your working tree when the check started.
`(base 43-60)` after a `new:` or `match:` line, with the file's old path if it was renamed,
says where that side is in the commit on the `compared with` line; with nothing after it, its
lines there are the same. `(all lines new)` means that commit does not have that side's code
there: it is new, or was moved or wholly re-written.

Look at the repository and choose `reuse` (call the existing code), `extract` (move one
implementation somewhere both can use) or `keep` (keep both). Keep both is the default.

Before you choose, answer two questions about the pair, with evidence. Do the two sides do
the same job, not just look alike? Has one side ever been changed without the other, or
written without something the other already had? Run `git log -L <start>,<end>:<file> <base>`
on each side, where `<base>` is the commit on the `compared with` line: use the side's `base`
lines (and path) where it shows them, else its printed lines, and skip a side marked
`(all lines new)`. A name after the `base` lines, as in `(base 1-7 alpha)`, is the function
there in that commit: the side's function was renamed, or replaced that code; say which. Then
look at what this branch changes on each side. A change made to one side that the other
needed too, then or later, is the failure that (1) below asks you to name, already seen: it
meets (1), and common code that has drifted this way is not boilerplate. A history that
starts at a commit adding the whole range (a moved file, or a shallow clone:
`git rev-parse --is-shallow-repository` prints `true`) shows nothing either way: say that the
question is not verified, not that the code never drifted.

- Choose reuse or extract only when both hold, with evidence (file and line), for the
  two sides or, as below, for a part of each: (1) the two sides implement the same rule or
  behaviour, so that changing one and forgetting the other would make the program wrong or
  inconsistent; name that failure; and (2) both sides can import the shared code, and you
  say what would change. Saving lines, tidiness, or having many small copies is not enough.
- Keep both otherwise, with evidence (file and line): what differs (other than a change one
  side got and the other needed), what is already shared, that the common part is
  boilerplate that has never drifted (a guard, an error check, a request wrapper, a handler
  skeleton), or what stops sharing. "They are separate parts" is not enough.
- Decide each finding on its pair. When the two sides do different jobs but a part of each
  (a step, a loop, a run of statements) does the same one, you may extract that part, when
  (1) and (2) hold for the part: name the failure that changing it on one side and
  not the other would cause, and say where both sides would import it from and what would
  change. Record it as `extract`, with the part's lines on both sides in your evidence. A
  common part that is boilerplate, as above, stays. Other copies are for **Families** below.
- A comment in the code is a claim to check, not evidence.
- Say what you could not verify.

**Families.** Several findings, or a large `company:`, can point at one family of copies:
one function written once per framework, per client (sync and async), or per adapter. toki
does not list families; when the findings show you one, look for its other members in the
repository. After you have decided each finding, you may make one abstraction for the
family, but only when both hold, with evidence (file and line), as for a pair: (1) changing
one member and forgetting another would make the program wrong or inconsistent; name that
failure; and (2) every member can import the shared code. List the members, and say from
`git log -L` on each whether one was changed without the others, then or later. In a large
family you may read only some members: say which you did not read. Members that do one job
in different ways (another router, an adapter with its own algorithm) are siblings, not
copies: leave them out. Keeping the copies is the default.

Record your decision for each finding as soon as you make it:

```bash
toki answer <finding> --agent --decision reuse|extract|keep --evidence "<file:line, and why>"
```

**Act on your decisions.** They are yours to make and to act on: toki asks for no one's yes.
Whether to make the change a `reuse`, an `extract` or a family calls for, now or later, and
whether to ask anyone first, is your judgement. What the user has told you, and this
repository's own rules on changes, tests, commits and merges, hold for it as for any other
change. After a change, run the tests that cover what it touched: if you cannot make them
pass, undo it, and if no test covers it, say so.

**Report what came of it.** List each finding you changed code for, and each `reuse`,
`extract` or family you chose and did not make, with its evidence (and why not), then the
number you kept, or "none" when the check showed no finding. Do not list the kept ones, and
do not ask the user to go through the findings: your evidence for each is in the saved run.

If the user says of their own accord whether a finding is a real copy or re-write, record
only what they said, in their words:

```bash
toki answer <finding> copy|not-copy [--changed|--no-change] [--decision reuse|extract|keep] [--note "<their words>"]
```

`copy` or `not-copy` is their word on whether it is a real copy, not on whether your decision
was right. `--changed` or `--no-change` says whether they approved a change it led to; add
`--planted` only if they say the copy was a test. Leave out what they have not said: an
answer given again keeps what it leaves out and changes what it gives.

If the check was given `-C` or `--home`, give `toki answer` the same, so that it finds the
check's saved run. It writes into the latest saved run that showed the finding, so run it
even after a fix made the finding go away; it accepts the start of an id when no other
finding's id starts so. Saved runs quote this repository's code and are kept outside it:
never copy a saved run, or text from one, into a repository.
