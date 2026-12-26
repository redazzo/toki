---
hide:
  - navigation
  - toc
---

<div class="tk-hero" markdown>

<h1 class="tk-brand"><span class="tk-mark"></span><span class="tk-wordmark">toki</span></h1>
<p class="tk-adze">The codebase adze</p>

<p class="tk-tagline">Catch exact and near-duplicate code written by coding agents.</p>

Coding agents frequently re-implement logic that already exists in your repo because their
context windows only show a slice of the codebase. The duplicated code passes tests, and
reviewers rarely spot the original since it isn't in the diff. Over time, these clones
*drift*: a bug fix or behavior change lands in one copy, while the other quietly falls behind.

toki detects these clones and reports them as verifiable facts: the exact locations of both
implementations, plus either their cosine similarity in embedding space or a hash proof of
duplication. toki leaves the refactoring decision to your coding agent—which has full access
to the repo and its git history, and makes the change when one is warranted.

[Get started](getting-started.md){ .md-button .md-button--primary }
[View on GitHub](https://github.com/redazzo/toki){ .md-button }

</div>

<div class="tk-terminal" markdown>

```console
$ toki check
toki check: 1 finding
  compared with 3f9c1d2a7b4e, where your branch left main, under config v6

f-3c2a9e01b47d5f10  proof, cosine 0.912 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/order.ts:30-52 roundTotal (base 30-41)
  match: src/cart.ts:12-31 roundPrice
  lines: new 32-50 = match 14-29
  proof: the largest matched run is a copy with identifiers or literals changed
```

</div>

## Two complementary modes

Both modes use the same comparison engine on different inputs.

<div class="grid cards" markdown>

-   :material-source-branch-check:{ .lg .middle } __Diff check: `toki check`__

    Compares new or modified functions and code blocks against a repo-wide index right when
    they're introduced—when cleanup is cheapest. Your coding agent runs it before proposing a
    commit. The first check makes the index, which takes a few minutes; after that, checks
    finish in seconds.

    [Getting started](getting-started.md)

-   :material-magnify-scan:{ .lg .middle } __Repo sweep: `toki sweep`__

    Runs an all-pairs comparison across every function and block in a single commit to
    surface existing duplication, grouped into copies and near copies.
    On an existing codebase, start here.

    [Sweeping a repository](sweep.md)

</div>

## Design principles

<div class="tk-features" markdown>

-   :material-file-check-outline:{ .lg .middle } __Checks real code, not intent__

    Runs after the code is written, comparing actual implementations instead of relying on
    the agent's description of what it plans to write.

-   :material-code-braces:{ .lg .middle } __Function and sub-block granularity__

    Catches duplicated loops and branches even when the surrounding functions look completely
    different.

-   :material-target:{ .lg .middle } __Only flags new duplication__

    Evaluates only the code touched by your diff, so incremental PRs are never dinged for
    pre-existing duplication.

-   :material-scale-balance:{ .lg .middle } __Evidence, not opinions__

    Reports a cosine score or hash proof alongside exact file and line coordinates. toki
    doesn't judge; your agent investigates and decides using repo history.

-   :material-shield-check-outline:{ .lg .middle } __Non-blocking__

    Fails open. On an error or timeout, `toki check` prints the cause and fix and exits `0`,
    so it never breaks your workflow.

-   :material-lock-outline:{ .lg .middle } __Local by default__

    Shipped configs embed code locally and make zero external LLM calls—your source code
    never leaves your machine. Prefer a hosted embedding model? Name it in your config, and
    every run says where your code is going.

</div>

## Empirical results at a glance

We evaluated toki on several public repos and deployed it on one private repo. See
[Evidence and limits](evidence.md) for the full methodology and caveats.

- **Catches real drift.** Across all five evaluated repos, toki surfaced drifted clones where
  a fix had landed in one copy but missed its twin.
- **Mixed effect on agent decisions.** Agent sessions given toki findings matched historical
  maintainer consolidations in 4 of 8 runs, versus 2 of 8 without, but kept intentional
  duplicates in only 2 of 4, versus 4 of 4 without.
- **Fast once indexed.** Once the first index is made (a few minutes), checks complete in
  5–11 seconds, so
  they fit inside an agent's normal commit loop.

## Status

toki supports **TypeScript** and **Python** on Linux and other POSIX systems. It is currently
report-only: it emits findings and logs decisions, and your coding agent decides what to
change. Current release: **0.10.0**, in which the agent still asks you before it changes code
because of a finding ([what differs](getting-started.md#5-let-coding-agents-run-checks)). Open
source under the [MIT License](https://github.com/redazzo/toki/blob/main/LICENSE).
