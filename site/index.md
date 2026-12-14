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
that looks alike, and reports each match as facts: where the two pieces are, how alike an
embedding model finds them, and whether their statements are a proven copy. The agent, or
you, then reads both and decides whether to reuse the existing code, pull both into a
shared helper, or keep both.

[Get started](getting-started.md){ .md-button .md-button--primary }
[View on GitHub](https://github.com/redazzo/toki){ .md-button }

</div>

<div class="tk-terminal" markdown>

```console
$ toki check
toki check: 1 finding
  compared with 3f9c1d2a7b4e under config v6

f-3c2a9e01b47d5f10  proof, cosine 0.912 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/order.ts:30-52 roundTotal
  match: src/cart.ts:12-31 roundPrice
  lines: new 32-50 = match 14-29
  proof: the largest matched run is a copy with identifiers or literals changed
```

</div>

## What it does

<div class="tk-features" markdown>

-   :material-file-check-outline:{ .lg .middle } __Checks what was written, not what was planned__

    It runs after the code exists, so it compares real code with real code.

-   :material-code-braces:{ .lg .middle } __Compares functions and blocks__

    A duplicated loop is found even when the functions around it differ.

-   :material-target:{ .lg .middle } __Looks only at what a change touches__

    Only the functions and blocks your change touches are compared, so old duplication
    elsewhere is not reported against a new edit.

-   :material-scale-balance:{ .lg .middle } __States facts, not opinions__

    A finding says where the two pieces are and how alike they are, or that one is a proven
    copy. Nothing judges the pair: the agent decides, with evidence from the repository.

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

    The shipped configs and the repository's own.

-   :material-graph-outline: [How it works](how-it-works.md)

    From a diff to findings: parsing, embeddings, search and proofs.

-   :material-lock-outline: [Where your code goes](privacy.md)

    Under the shipped configs, your code stays on your machine.

-   :material-help-circle-outline: [FAQ](faq.md)

    Languages, speed, cost, and what happens when a check fails.

</div>

## Status

toki works on **TypeScript** and **Python** repositories, on Linux and other POSIX systems. It is in its
report-only phase: it shows findings and records the answers to them, so that the
decisions made on them can be measured before anything acts on a finding by itself. The current
release is **0.6.0**. toki is open source under the
[MIT License](https://github.com/redazzo/toki/blob/main/LICENSE).
