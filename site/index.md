---
hide:
  - navigation
  - toc
---

<div class="tk-hero" markdown>

<h1 class="tk-brand"><img src="assets/logo.svg" alt=""><span class="tk-wordmark">toki</span></h1>
<p class="tk-adze">The codebase adze</p>

<p class="tk-tagline">Finds new code that copies or re-writes code already in your repository.</p>

Coding agents write a lot of code fast, and they often write a function the codebase
already has, under another name, in another file. Review rarely catches it, because the
original isn't in the diff. toki looks at the diff, searches the whole codebase for code
that does the same job, and reports each match with the lines that match and what to do
about it. The agent, or you, then decides whether to reuse the existing code, pull both
into a shared helper, or keep both.

[Get started](getting-started.md){ .md-button .md-button--primary }
[View on GitHub](https://github.com/redazzo/toki){ .md-button }

</div>

<div class="tk-terminal" markdown>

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

</div>

## What it does

<div class="tk-features" markdown>

-   :material-file-check-outline:{ .lg .middle } __Checks what was written, not what was planned__

    It runs after the code exists, so it compares real code with real code.

-   :material-code-braces:{ .lg .middle } __Compares functions and blocks__

    A duplicated loop is found even when the functions around it differ.

-   :material-target:{ .lg .middle } __Blames a change only for its own lines__

    Old duplication is not reported against a new edit.

-   :material-volume-off:{ .lg .middle } __Prefers silence to bad advice__

    A wrong finding costs more than a missed one, so the judge is told to pick a verdict
    that asks for no change whenever it is in doubt.

-   :material-shield-check-outline:{ .lg .middle } __Never gets in the way__

    If a check fails or runs out of time, it says why and still exits 0. Your work
    carries on.

-   :material-eye-outline:{ .lg .middle } __Only reports__

    A check changes no file. What to do with a finding is up to the agent and you.

</div>

## Where to go next

<div class="grid cards" markdown>

-   :material-rocket-launch-outline: [Getting started](getting-started.md)

    Install toki, set up one repository and run the first check.

-   :material-console: [Commands](commands.md)

    Every command, its options and what it prints.

-   :material-text-search: [Reading findings](findings.md)

    What a finding says, and how to answer it.

-   :material-cog-outline: [Configuration](configuration.md)

    The shipped configs, the repository's own, and choosing the judge.

-   :material-graph-outline: [How it works](how-it-works.md)

    From a diff to a verdict: embeddings, search and the judge.

-   :material-lock-outline: [Where your code goes](privacy.md)

    What stays on your machine, and what goes to the judge.

-   :material-help-circle-outline: [FAQ](faq.md)

    Languages, speed, cost, and what happens when a check fails.

</div>

## Status

toki works on **TypeScript** and **Python** repositories, on Linux and other POSIX systems. It is in its
report-only phase: it shows findings and records your answers to them, so that its
precision can be measured before anything acts on a finding by itself. The current
release is **0.2.0**. toki is open source under the
[MIT License](https://github.com/redazzo/toki/blob/main/LICENSE).
