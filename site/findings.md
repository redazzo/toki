# Reading findings

A finding says: this new code and that existing code look alike, or one is a proven copy of
the other; here is where each one is. It states facts only. Whether the two do the same job,
and what to do about it, is for the coding agent, or you, to decide.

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
| `compared with` | Once per run: the commit your work was compared with, and the config. Match line numbers refer to that commit. |
| id and how it was found | `f-` and 16 hex digits, then `proof` when equal hashes prove a copy, or `cosine <score> (<model>)`: how alike that embedding model finds the two pieces, at most 1. The id stays the same through unrelated edits. |
| `new` | The code in your change: file, line range and function. |
| `match` | The existing code it looks like. |
| `lines` | Shown only when the matched lines are not both units whole, as for a proven run: which lines match which. |
| `proof` | Shown only when the match is a proven copy: the code is equal once names, literals and layout are set aside. A fact, not an opinion. |
| `company` | Shown only when more code than the pair matches what it shares: how many functions share the proven run (the match among them), or how many other units sit near the new code, and how many files and modules they are in. A large company says the pair is one of a family. |

## Deciding what to do

A finding is evidence, not an order, and a cosine finding is often not a copy at all: two
pieces can look alike and do different jobs. Before acting on one, check that the two
pieces of code really behave the same, including edge cases: two functions that round
money may round differently. Two adapters for different platforms can look alike and
still belong apart.

The section `toki setup` adds to `CLAUDE.md` or `AGENTS.md` tells a coding agent to read
each finding, check both sides' history with `git log -L`, decide `reuse`, `extract` or
`keep` with evidence (keep both unless changing one and forgetting the other would make the
program wrong), and change nothing without your yes.

## Recording answers

Answers are how the findings, and the decisions made on them, are measured. The agent records its decision with
[`toki answer`](commands.md#toki-answer), you record whether the finding was right, and
[`toki history`](commands.md#toki-history) counts the answers across the saved runs.

## Where findings are kept

Each check saves a run folder under toki's home (`~/.local/share/toki` by default), with a
`findings.json` that holds every finding in full. `toki check --json` prints the same
document. The home is kept outside your repository, because runs quote code.

The full guide is [Check a diff](https://github.com/redazzo/toki/blob/main/docs/guides/checking-a-diff.md); every field of
`findings.json` is in the
[findings schema](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md#findings-schema).
