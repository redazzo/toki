---
hide:
  - navigation
  - toc
---

<div class="tk-hero" markdown>

<h1 class="tk-brand"><img src="assets/logo.svg" alt=""><span class="tk-wordmark">toki</span></h1>
<p class="tk-adze">The codebase adze</p>

<p class="tk-tagline">Finds code that copies or re-writes code already in your repository.</p>

A coding agent writes code from what is in its context window: the task, the files it has
opened and the results of its searches, but rarely the whole repository. When a task needs a
helper, writing one is the cheapest course of action, and if an equivalent helper already
exists three directories away, the agent has written a copy. A copy that works passes the
tests, and review seldom catches it, because the original is not in the diff. Over time the
two copies drift apart: a fix reaches one and not the other.

toki finds such copies and reports each one as facts: where the two pieces lie, and either how
alike an embedding model finds them or a proof that one copies the other. The coding agent
that ran the check then reads both sides and their history, and decides whether to reuse the
existing code, extract one shared implementation, or keep both. Nothing changes without your
approval.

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

## Two modes

toki performs one comparison on two different inputs.

<div class="grid cards" markdown>

-   :material-source-branch-check:{ .lg .middle } __The diff check: `toki check`__

    Compares the functions and blocks that your branch adds or changes with an index of the
    whole codebase, while undoing a copy still takes one edit. A coding session runs it
    before it proposes a commit. Once the index is built, a check takes seconds.

    [Getting started](getting-started.md)

-   :material-magnify-scan:{ .lg .middle } __The sweep: `toki sweep`__

    Compares every function and block in one commit with every other, and lists the copies
    and near-copies already present, in groups. You, or a coding session, then decide which
    to merge.

    [Sweeping a repository](sweep.md)

</div>

## What it does, and what it does not

<div class="tk-features" markdown>

-   :material-file-check-outline:{ .lg .middle } __Checks code that exists__

    It runs after the code is written, so it compares real code with real code rather than
    a description of what the agent intends to write.

-   :material-code-braces:{ .lg .middle } __Compares functions and blocks__

    A copied loop or branch is found even when the functions around it differ.

-   :material-target:{ .lg .middle } __Blames a change only for its own copies__

    A check compares only the code that your change touches, so a copy that was already
    present elsewhere is not attributed to a new edit.

-   :material-scale-balance:{ .lg .middle } __States facts, not opinions__

    A finding gives a cosine or a proof, and both sides' places. toki judges nothing: the
    agent decides each finding with evidence from the repository.

-   :material-shield-check-outline:{ .lg .middle } __Never blocks your work__

    If a check fails or runs out of time, it says why, gives the fix and exits 0. The
    session carries on.

-   :material-lock-outline:{ .lg .middle } __Keeps your code on your machine__

    The shipped configurations embed code with a local model and call no other model, so
    no code leaves the machine.

</div>

## What to expect

toki has been measured on a handful of public repositories and used on one private one; the
[evidence and limits](evidence.md) page sets out what was measured and what was not. In brief:

- **It finds the copies that matter.** In each of the five repositories on which toki was
  tried, it paired a copy that had drifted, one that a fix had reached and its twin had not.
- **It helps the agent consolidate.** With the findings, agents matched the consolidations
  that maintainers later made in 4 of 8 sessions, against 2 of 8 without them.
- **It costs reading.** About four in five cosine findings are not copies, and sessions with
  toki cost 61% more and took 2.5 times as long, because the agent reads every finding.

## Status

toki works on **TypeScript** and **Python** repositories, on Linux and other POSIX systems.
It is in its report-only phase: it shows findings and records the answers to them, so that the
decisions made on them can be measured before anything is allowed to act on a finding by
itself. The current release is **0.6.1**. toki is open source under the
[MIT License](https://github.com/redazzo/toki/blob/main/LICENSE).
