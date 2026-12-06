# toki

toki finds new code that copies or re-writes code already in your repository.

Coding agents write a lot of code fast, and they often write a function the codebase
already has, under another name, in another file. Review rarely catches it, because the
original isn't in the diff. toki looks at the diff, searches the whole codebase for code
that does the same job, and reports each match with the lines that match and what to do
about it. The agent, or you, then decides whether to reuse the existing code, pull both
into a shared helper, or keep both.

```console
$ toki check
toki check: 1 finding

f-3c2a9e01b47d5f10  reuse_existing (confidence medium)
  new:   src/order.ts:30-52 roundTotal
  match: src/cart.ts:12-31 roundPrice
  lines: new 32-50 = match 14-29
  proposed: call roundPrice from roundTotal instead of repeating it
  reasoning: both round a money amount half-up to two decimals and clamp negatives to 0
```

## What it does

- **Checks what was written, not what was planned.** It runs after the code exists, so it
  compares real code with real code.
- **Compares functions and blocks.** A duplicated loop is found even when the functions
  around it differ.
- **Blames a change only for its own lines.** Old duplication is not reported against a
  new edit.
- **Prefers silence to bad advice.** A wrong finding costs more than a missed one, so
  the judge is told to pick a verdict that asks for no change whenever it is in doubt.
- **Never gets in the way.** If a check fails or runs out of time, it says why and still
  exits 0. Your work carries on.
- **Only reports.** A check changes no file. What to do with a finding is up to the agent
  and you.

## Where to go next

Start with [Getting started](getting-started.md). The sidebar lists every page.

## Status

toki works on **TypeScript** repositories, on Linux and other POSIX systems. It is in its
report-only phase: it shows findings and records your answers to them, so that its
precision can be measured before anything acts on a finding by itself. The current
release is **0.2.0**. toki is open source under the
[MIT License](https://github.com/redazzo/toki/blob/main/LICENSE).
