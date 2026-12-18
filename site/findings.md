# Reading findings

A finding states that a piece of new code and a piece of existing code look alike, or that one
is a proven copy of the other, and where each lies. It consists of facts that you can verify.
Whether the two pieces do the same job, and what to do about it, is for the coding agent, or
for you, to decide.

## Anatomy of a finding

```text
toki check: 2 findings
  compared with 3f9c1d2a7b4e under config v6

f-3c2a9e01b47d5f10  proof, cosine 0.912 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/order.ts:30-52 roundTotal
  match: src/cart.ts:12-31 roundPrice
  lines: new 32-50 = match 14-29
  proof: the largest matched run is a copy with identifiers or literals changed
  company: the match and 2 other functions share the run at new lines 34-41, 3 functions in 2 files and 2 modules

f-9b41d07e2c5a8f36  cosine 0.781 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/report.ts:88-120 formatRows
  match: src/export.ts:40-71 renderTable
```

| Line | Meaning |
|---|---|
| `compared with` | Once per run: the commit with which your work was compared, and the configuration. |
| id and how it was found | `f-` and 16 hex digits, then `proof` when equal hashes prove a copy, or `cosine <score> (<model>)`: how alike that embedding model finds the two pieces, at most 1. The id is the same on every run until either side's code, file or function name changes. |
| `new` | The code in your change: file, lines and function. |
| `match` | The existing code that it resembles. |
| `lines` | Shown when the matched lines are not both units whole, as for a proven run: which lines match which. |
| `proof` | Shown when the match is a proven copy: the run is equal once names, literals and layout are set aside, either verbatim or renamed. |
| `company` | Shown when more code than the pair shares the match: for a proof, how many functions share the proven run; for a cosine, how many other units lie near the new one; and the files and modules they occupy. A large company indicates that the pair belongs to a family. |

Match line numbers refer to the commit on the `compared with` line, and new ones to your
working tree when the run started. There is one exception: a check also compares the new code
with itself, so that two new copies in one change find each other, and a match that is itself
new code carries working-tree lines. The text does not mark that case, so read such a match in
the working tree.

`toki check --json` prints the same findings as one JSON document, with one field more: an
`existing` pointer, an indexed function that both sides resemble. In the reads made so far it
seldom named a real helper, so the text leaves it out.

## Proof and cosine are different kinds of fact

A **proof** is certain: four consecutive statements in each side hash to the same value once
names, literals and layout are normalised, so the run was copied. It does not follow that
sharing the code is right.

A **cosine** says only that the embedding model finds the two pieces alike. Most cosine
findings are not copies: on the saved runs used to set the cut, about four in five were not.
Every saved pair lay at or above 0.70, and any higher cut lost real copies at once, so the cut
is set there; the cost of that choice is reading. A re-write below 0.70 is found only by a
proof.

## Deciding what to do

A finding is evidence, not an instruction. Before acting on one, establish two things:

1. **Do the two pieces do the same job,** including at the edges? Two functions that round
   money may round differently, and two adapters for different platforms can look alike and
   still belong apart.
2. **Has one side ever changed without the other?** Run `git log -L <start>,<end>:<file>` on
   each side. A fix that reached one side and that the other needed too is *drift*, and drift
   is what distinguishes a copy worth fixing from a copy worth keeping. A finding does not
   state it, so it must be read from the history. A history that begins with one commit adding
   the whole range (a moved file, or a shallow clone) shows nothing either way.

Then choose one of three decisions:

| Decision | When |
|---|---|
| `keep` | The default. What differs, what is already shared, or a common part that is boilerplate and has never drifted (a guard, an error check, a request wrapper). |
| `reuse` | The two implement one rule, so that changing one and forgetting the other would make the program wrong, and the new side can call the existing code. |
| `extract` | As for `reuse`, but the shared implementation moves to a place that both sides can import. It may cover only a common part of two otherwise different pieces. |

Saving lines or tidiness is not a reason to share code. The section that `toki setup` adds to
`CLAUDE.md` or `AGENTS.md` gives a coding agent these rules in full: it decides each finding
with evidence (file and line), and changes nothing without your approval.

**Families.** Several findings, or a large company, may point at one function written once per
framework, per client or per adapter. toki does not list families. The agent may look for the
other members and propose one abstraction for the family, under the same two conditions, and
asks you first.

## Recording answers

Answers are how the findings, and the decisions made on them, are measured. The agent records
its decision with [`toki answer`](commands.md#toki-answer), and lists every finding in its
report for you to answer. You state whether the finding names a real copy, and whether it led
to a change; [`toki history`](commands.md#toki-history) counts the answers across the saved
runs.

## Where findings are kept

Each check saves a run folder under toki's home (`~/.local/share/toki` by default), with a
`findings.json` that holds every finding in full. The home is kept outside your repository,
because runs quote code: never copy a run, or text from one, into a repository.

The full guide is
[Check a diff](https://github.com/redazzo/toki/blob/main/docs/guides/checking-a-diff.md);
every field of `findings.json` is in the
[findings schema](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md#findings-schema).
