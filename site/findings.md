# Reading findings

A finding reports that a new function or block is either close to existing code in embedding
space or a proven copy of it, along with exact coordinates for both. Findings are strictly
verifiable facts—your coding agent decides whether the two sides are functionally equivalent
and worth refactoring, and makes the change itself when they are.

## Anatomy of a finding

```text
toki check: 2 findings
  compared with 3f9c1d2a7b4e, where your branch left main, under config v6

f-3c2a9e01b47d5f10  proof, cosine 0.912 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/order.ts:30-52 roundTotal (base 30-41)
  match: src/cart.ts:12-31 roundPrice
  lines: new 32-50 = match 14-29
  proof: the largest matched run is a copy with identifiers or literals changed
  company: the match and 2 other functions share the run at new lines 34-41, 3 functions in 2 files and 2 modules

f-9b41d07e2c5a8f36  cosine 0.781 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/report.ts:88-120 formatRows (all lines new)
  match: src/export.ts:40-71 renderTable
```

| Field | Meaning |
|---|---|
| `compared with` | Shown once per run: the commit your work is compared with (where your branch left the main branch, which it names) and the config. |
| ID & mechanism | `f-` + 16 hex chars, followed by `proof` (deterministic hash match) and/or `cosine <score> (<model>)` (embedding similarity, max 1.0). The ID is deterministic and stays stable until either side's code, file, or name changes. |
| `new` | The function or block in your diff: file, line range, and function name. `(base 30-41)` gives its lines in the `compared with` commit when they differ there (and its old path, if the file was renamed, and the function there, if it is another: a rename, or code it replaced); `(all lines new)` says that commit does not have it. |
| `match` | The code it resembles, marked the same way when its place in the `compared with` commit differs: when your diff touched it, or moved it by changing lines above it. |
| `lines` | Shown when the match covers only part of the two sides (e.g., a proven statement run), mapping the exact line ranges. |
| `proof` | Shown for proven copies: indicates whether the normalized statement run is a verbatim copy or renamed. |
| `company` | Shown when other code shares the match: for proofs, how many functions share the proven run; for cosines, how many other functions or blocks sit near the new one, plus their file and module spread. A large company signals a broader clone family. |

Every line number points to your working tree at the start of the run, on both sides and in
the `lines` and `company` lines. Where a side is in the `compared with` commit, for
`git log -L`, is what its `(base …)` says, or its own lines when nothing follows them.

`toki check --json` outputs the same findings plus an `existing` field pointing to an indexed
function that both sides resemble. Because it rarely surfaced a useful shared helper in
testing, text output omits it.

## Proofs vs. cosines

A **proof** is deterministic: four consecutive statements on both sides hash identically
after normalizing identifiers, literals, and whitespace. That guarantees the code was copied,
though not that it *should* be consolidated (duplication can be intentional).

A **cosine** only measures proximity in embedding space. Most cosine findings are not true
clones—roughly 4 in 5 pairs in our calibration set weren't. Because every logged pair scored
at least `0.70` and raising the cut immediately dropped real clones, `v6` sets the
cut at `0.70` and accepts the review overhead. Any re-implementation scoring below
`0.70` can only be caught via a proof.

<a id="the-decision-protocol"></a>

## The rules

Treat every finding as evidence, not a mandate. Before acting, check two things:

1. **Are they functionally equivalent, including edge cases?** Two currency-rounding functions
   might use different rounding modes; two platform adapters might look identical but need to
   stay decoupled.
2. **Has one evolved without the other?** Run `git log -L <start>,<end>:<file> <base>` on
   both sides, where `<base>` is the `compared with` commit. If a side shows `(base …)`, use
   those lines (and the old path, if the file was renamed); otherwise use its printed lines.
   Skip a side marked `(all lines new)`: it has no history there. If a bug fix landed in one
   copy while the other needed it too, that's *drift*—the strongest signal that duplication
   is hurting you. Since findings don't report drift yet, check git history. (Note: history
   starting at a single commit—like a file move or shallow clone—is inconclusive.)

Then pick one of three decisions:

| Decision | When to use it |
|---|---|
| `keep` | The default. Use when the two sides differ in behavior, already share what they should, or only share benign boilerplate (guards, error checks, request wrappers) that hasn't drifted. |
| `reuse` | Both sides implement the same rule—changing one without the other would break correctness—and the new code can call the existing function directly. |
| `extract` | Same as `reuse`, but the shared logic should move to a common module imported by both sides. Works for shared sub-blocks inside otherwise distinct functions too. |

Don't consolidate just to shave off lines or make code "tidier." `toki check` prints these
rules after its findings (`toki instructions --decide` prints them alone), and the section
`toki setup` adds to `CLAUDE.md` / `AGENTS.md` tells the agent to follow them: it must have
file-and-line evidence for every decision. It then acts on its own judgement, without asking
you first. To require your approval, say so in that file, outside the toki section.

**Clone families.** Multiple findings or a large `company` often point to a pattern
re-implemented once per framework, client, or adapter. toki doesn't enumerate families
automatically, but your agent can find the remaining siblings and build a single
abstraction—subject to the same two checks.

## Recording answers

Logging answers lets you measure precision over time. Your agent records its decision with
[`toki answer`](commands.md#toki-answer), and its summary lists what it changed or would change
and how many findings it kept. You don't have to review findings, but you can log whether one
was a real clone and whether it led to a change you approved, and
[`toki history`](commands.md#toki-history) tracks the totals of your answers across runs.

## Where findings are stored

Every check that gets as far as starting its run writes a run folder in toki's home (the folder
where toki keeps indexes and saved runs; `~/.local/share/toki` by default), with a full
`findings.json`. toki never deletes these folders: delete old ones by hand
([FAQ](faq.md#how-much-disk-does-toki-use-and-how-do-i-clean-up)). Runs quote source code, so
never copy run files into a repository. If you put the home inside the repo being checked, toki
makes git ignore its folder there ([Where your code goes](privacy.md#what-stays-local)).

See [Check a diff](https://github.com/redazzo/toki/blob/main/docs/guides/checking-a-diff.md)
for the full guide, and the
[findings schema](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md#findings-schema)
for every field in `findings.json`.
