# The full-repo sweep, step 1: the user's audit of the unit-layer hand reads

A correction of step 1's unit-layer figures. It names the entries it corrects:
[the hono rerun](./2026-11-30-sweep-step1-hono-rerun.md) (its copy and near-copy
precision) and [the private half](./2026-11-30-sweep-step1-private.md) (its private
figures and its Decision's rule 4). [The first entry](./2026-11-29-sweep-step1.md) holds the
Question and is not changed by this audit; its hono figures were already superseded by the
rerun. Those entries are left as they were (append-only). The private side is reported by
counts only, under
[ADR-0014](../../docs/decisions/0014-experiments-send-cleared-target-code-to-an-llm.md).

## Question

The first entry's Question lets the user audit any subset of the hand reads (D4). The user
audited **every delivered copy and near-copy group** that was read on both halves: 35 on
hono and 29 on the trial repository. This entry asks what the step's figures and Decision
become when the user's call replaces Claude's label wherever the two differ. The rule stays
the first entry's.

## Arms

One arm: the user's calls. For each item, the user read both sides' code, then marked agree
or disagree with Claude's label, sometimes with a note. Where the user disagreed, the item's
label is flipped. The sheets showed Claude's label and reason, so the audit was not blind to
them. They did not show `p1`'s verdict.

The sheets were built by a throwaway script from each run's `keys.json` and `labels.json`
(delivered groups only, both sides' code at the pinned commit). The hono sheet is in
`.cache/experiments/sweep-hono-v1/audit-hono.md`. The private sheet is in the repository's
data directory, `~/.local/share/yotadiff/yotate-video-vault-9c719b22/experiments/audit-private.md`,
outside this working tree.

## Dataset snapshot

The same runs as the corrected entries: hono `v4.13.19` at
`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee` (the rerun's outputs), and the trial repository
at `4144465b0d45f76a9359ce6750fef06cafc05bff` (the private half's outputs). SHA-256:

| File | SHA-256 |
|---|---|
| hono sheet, as the user left it | `9f7f9c89fd1228ebfcbcd8739624687624d05543c3e5051dd591fd619d8572c0` |
| private sheet, as the user left it | `01cb8207a3ce6320acf3b2be4fcfbc408f5cb1d15c229b3b8da097282b82ee3a` |
| [`runs/2026-11-30-sweep-step1-audit/audit-hono.json`](./runs/2026-11-30-sweep-step1-audit/audit-hono.json) | `475c677613f32875b71288f7754306d46df5e536e2b84d153b7752be7dd7b5dd` |

`audit-hono.json` holds one row per hono item: Claude's label and reason, whether it is a
deprecated-adapter pair, the user's call and note, and the label that counts. No such file is
kept for the private side, beyond the sheet in the data directory.

## Config

Unchanged from the corrected entries: `config/v1.toml` (`version = "v1"`), roots `["src"]` at any depth.

## Metrics

**Calls.** The user agreed with 59 of 64 labels. All 5 disagreements turn **not worth acting
on** into **worth acting on**:

| Half | Layer | Items | Disagreed | Worth acting on, before → after |
|---|---|---|---|---|
| hono | copies | 20 | 0 | 5 → 5 |
| hono | near-copies | 15 | 3 | 6 → 9 |
| private | copies | 15 | 2 | 13 → 15 |
| private | near-copies | 14 | 0 | 13 → 13 |

- **hono's 20 deprecated-adapter pairs** (15 copy groups, 5 near-copy groups, each pairing a
  deprecated core adapter with its successor package): the user agreed with every one, as
  not worth acting on. None of the 3 hono flips is such a pair.
- **The 3 hono flips:** `near_copies-05`, the header loops of two Lambda processors in one
  package ("Consider pulling these out into a common headers helper"); `near_copies-07`, the
  attribute and style fast-path loops in `src/jsx/utils.ts` ("worth highlighting, to suggest
  putting into a helper"); and `near_copies-23`, three branches of `appendTrailingSlash`
  sharing a redirect condition. The user's note on the last one marks a possible
  copy-and-paste bug: `!options.skip?.(…)` at line 134 against `!options?.skip?.(…)` at line
  150. On reading it, this is not a bug. Line 134 lies inside `if (options?.alwaysRedirect)`,
  which already proves `options` is defined, and line 150 lies outside it. The label flips on
  the user's call all the same.
- **The 2 private flips** are copy groups of short loops (3 and 6 lines) that Claude labelled
  too small to extract. The user asked for a closer look at whether extracting them is
  worth it in context.
- **Notes on agreed items:** 1 on hono and 8 on the private side. Most ask the finding to
  suggest a shared abstraction or reusable component, or to check that the shared intent and
  logic really match.

**Unit layers (rule 4), corrected.** Precision with 95% Wilson intervals:

| Layer | hono | private | Pooled (the rule) | Pooled, deprecated-adapter pairs left out |
|---|---|---|---|---|
| copies | 5 of 20, 0.25 (0.11–0.47) | 15 of 15, 1.00 (0.80–1.00) | **20 of 35, 0.57** (0.41–0.72) | 20 of 20, 1.00 (0.84–1.00) |
| near-copies | 9 of 15, 0.60 (0.36–0.80) | 13 of 14, 0.93 (0.69–0.99) | **22 of 29, 0.76** (0.58–0.88) | 22 of 24, 0.92 (0.74–0.98) |

They were 18 of 35 (0.51) and 19 of 29 (0.66) pooled. The last column drops hono's 20
deprecated-adapter pairs (all labelled not worth acting on, all agreed) from the count, as a
suppression list for deliberate copies would. It is not the rule's figure.

## Decision

**Step 1 still fails its rule, and the private half's Decision stands.** Rules 2 (no block
finding through a container) and 3 (0 of 2 containers worth acting on) fail whatever the
audit says. Under rule 4, pooled copies are 0.57 and pooled near-copies 0.76, both under 0.8.

What the audit settles for what comes next:

- The deprecated-adapter pairs stay **not worth acting on**: the user confirmed all 20. So
  the gap between the pooled figures and the trial repository's own comes from deliberate
  copies, not from wrong labels.
- With those pairs left out, as a suppression list for deliberate copies would leave them
  out, pooled copies are 20 of 20 and near-copies 22 of 24. On the trial repository alone
  they are 15 of 15 and 13 of 14. These are the figures a smaller step 2 (copies and
  near-copies only, report-only, with a suppression list, no container layer) would stand
  on. That step is a new decision (the user's yes of 2026-11-30), not this rule's outcome.
- The samples stay small: 20 to 35 groups per figure. Reading 2 of the first entry still
  holds: they justify report-only at most, not a product precision figure.
