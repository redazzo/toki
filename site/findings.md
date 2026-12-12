# Reading findings

A finding says: this new code does what that existing code already does, here are the
lines that match, and here is what to consider doing.

## Anatomy of a finding

```text
f-3c2a9e01b47d5f10  reuse_existing (confidence medium)
  new:   src/order.ts:30-52 roundTotal
  match: src/cart.ts:12-31 roundPrice
  lines: new 32-50 = match 14-29
  proof: the largest matched run is a copy with identifiers or literals changed
  company: the match and 2 other functions share the run at new lines 34-41, 3 functions in 2 files and 2 modules
  proposed: call roundPrice from roundTotal instead of repeating it
  reasoning: both round a money amount half-up to two decimals and clamp negatives to 0
```

| Line | Meaning |
|---|---|
| id and verdict | `f-` and 16 hex digits, the verdict, and the judge's confidence (`low`, `medium` or `high`). The id stays the same through unrelated edits. |
| `new` | The code in your change: file, line range and function. |
| `match` | The existing code it duplicates. |
| `lines` | Which lines match which. Every claim can be checked by opening these lines. |
| `proof` | Shown only when the match is a proven copy: the code is equal once names, literals and layout are set aside. |
| `company` | Shown only when more code than the pair matches what it shares: how many functions share the proven run (the match among them), or how many other units sit near the new code, and how many files and modules they are in. A large company says the pair is one of a family. |
| `proposed` | The change the judge suggests. Advice, not an instruction. |
| `reasoning` | Why the judge thinks the two are the same. |

## Verdicts

The judge picks one verdict for each pair it reads.

| Verdict | Meaning | Usual response |
|---|---|---|
| `reuse_existing` | The new code does what the existing code already does. | Call the existing code. |
| `extract_shared` | The two share their logic, but neither can call the other as it stands. | Move one copy where both can use it. |
| `intentional` | Similar on purpose; the two are likely to change for different reasons. | Usually keep both. |
| `not_similar` | Alike on the surface only. | Not shown. |

The judge is told to choose a verdict that asks for no change whenever it is in doubt.

## Deciding what to do

A finding is evidence, not an order. Before acting on one, check that the two pieces of
code really behave the same, including edge cases: two functions that round money may
round differently. Two adapters for different platforms can look alike and still belong
apart.

The section `toki setup` adds to `CLAUDE.md` or `AGENTS.md` tells a coding agent to read
each finding, decide `reuse`, `extract` or `keep` with evidence, and change nothing
without your yes.

## Recording answers

Answers are how toki's precision is measured. The agent records its decision with
[`toki answer`](commands.md#toki-answer), you record whether the finding was right, and
[`toki history`](commands.md#toki-history) counts the answers across the saved runs.

## Where findings are kept

Each check saves a run folder under toki's home (`~/.local/share/toki` by default), with a
`findings.json` that holds every finding in full. `toki check --json` prints the same
document. The home is kept outside your repository, because runs quote code.

The full guide is [Check a diff](https://github.com/redazzo/toki/blob/main/docs/guides/checking-a-diff.md); every field of
`findings.json` is in the
[findings schema](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md#findings-schema).
