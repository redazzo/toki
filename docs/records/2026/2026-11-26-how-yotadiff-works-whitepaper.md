---
kind: record
date: 2026-11-26
status: historical
---

# How yotadiff Works: Embedding, Detection and Response

**Date:** 2026-11-26 · **Status:** a whitepaper on the mechanism, as the system stood at `cd20400`.
Like every record it is not revised: how the system works now is in the
[architecture](../../reference/architecture.md) and
[diff-check pipeline](../../reference/diff-check-pipeline.md) references.

## Summary

yotadiff detects when an agent's diff re-implements code the repository already has. It turns
each changed function and sub-block into a vector, finds the nearest existing ones, and asks an
LLM whether each pair is a real duplicate. Deterministic rules then decide whether a finding
goes to the agent, to a person or to a log.

Each part does what it is good at. Embeddings are cheap and recall-oriented, so they search
everything. The judge is slow but can reason about intent, so it reads only a shortlist. Rules
handle scope and permission, because neither model should decide what it may change.

This paper describes the mechanism as built and run under `config/v1.toml`. v1 is report-only:
every finding is logged and nothing reaches an agent.

### A worked example

In one benchmark case (`r024`, on the open-source framework hono), a model wrote this from a
description, without being shown the original:

```ts
const redirectToHtmlResponse = (res: Response): Response | false => {
  const redirectStatuses = [301, 302, 303, 307, 308]
  if (!redirectStatuses.includes(res.status)) {
    return res
  }
  const location = res.headers.get('Location')
  if (!location) {
    return false
  }
  const escaped = location.replace(/&/g, '&amp;') // four more replacements
  const html = `<!DOCTYPE html>...`               // shortened
  return new Response(html, { status: 200, headers: { /* ... */ } })
}
```

The repository already held the logic, in a method with another name in another file:

```ts
afterResponseHook: (res) => {
  if (REDIRECT_STATUS_CODES.has(res.status)) {
    const location = res.headers.get('Location')
    if (!location) {
      return false
    }
    const htmlBody = generateRedirectHtml(location)
    return new Response(htmlBody, { status: 200, headers: { /* ... */ } })
  }
  return res
}
```

The control flow is inverted, the status test uses a different structure and a helper call
became inline code. The original still ranked first of ten candidates, at cosine 0.840. The
judge answered `reuse_existing` at medium confidence, matched new lines 121–140 to existing
lines 58–69, and advised checking that the two HTML builders are equivalent first. Of the ten
pairs judged, this was the only actionable one.

This run used no cosine cut. It took 43.2 s: 42.7 s in ten judge calls, 0.4 s embedding and
under 3 ms searching.

## 1. The ideas

**Check what was written, not what was intended.** A tool asking "does this exist?" before
writing must search from a description, and the agent must remember to call it. After writing
there is real code to compare.

**Compare units of meaning.** The syntax tree gives functions and sub-blocks (loops, branches,
cases). A sub-block has its own vector, so a duplicated loop can be found even when the
functions around it differ.

**Hold a change responsible only for its own lines.** A modified function is checked, but a
match counts only if it overlaps changed lines. Old duplication is not blamed on a new edit.

**Similarity is evidence, not a verdict.** Two adapters for different platforms may look alike
and should stay apart. Cosine cannot tell; that question goes to the judge.

**Prefer silence to bad advice.** The costly error is a forced abstraction. The prompt tells the
judge to choose a non-actionable verdict when in doubt, and every rule after it can only
withhold.

**Never block.** Any error or timeout yields no findings and a logged failure.

## 2. Embedding

### What is embedded

Both sides pass the same filter. Functions under five statements, sub-blocks under three, tests,
type declarations, generated and vendored files are dropped. On hono this leaves 324 of 2,198
functions and 737 of 2,118 sub-blocks. The floor has a cost: short duplicates are never seen.

Each surviving unit is embedded as its **original source text**. A normalised form, with
identifiers as `ID1`, `ID2` and literals as their type, is also computed. It is used for
fingerprints, not embeddings: in testing, removing names dropped top-1 recall from 0.975 to
0.847 on one set and from 0.932 to 0.735 on the other. Independent authors solving one task
share its vocabulary, and the model uses it.

### From text to vector

1. The text goes to Qwen3-Embedding-0.6B, run locally at a pinned revision, with no instruction
   prefix because code-to-code search is symmetric.
2. The final token's last-layer state becomes a 1,024-dimension vector.
3. A unit over 2,047 tokens is halved at the statement boundary nearest its middle, repeatedly
   until each piece fits. The unit's vector is the mean of its pieces; nothing is truncated.
4. The vector is scaled to unit length, so an inner product is a cosine.

Mean-centring and whitening are implemented but off: whitening worsened ranking for this model.
Raw cosines therefore sit high. In retrieval runs the right match had a median of 0.971 and
0.954 on the two sets, and the median wrong candidate 0.583. The ranges overlap, with the lowest
right match at 0.668, so a threshold alone would not make a detector.

The specification also calls for structural features: nesting depth, loop count and calls made.
A function computes them, but nothing in the pipeline calls it; retrieval relies on the
embedding alone.

### Reuse

An index build caches each raw vector by text hash and embedder identity, which covers model,
revision, precision, device and pooling. Re-indexing embeds only changed text. Each build is
published whole, so a check never reads a half-built index.

## 3. Detection

### Search

The index holds the base commit. Search is exact inner product in FAISS, functions against
functions and sub-blocks against sub-blocks. Each unit keeps its ten best candidates, less any
below cosine 0.65.

- **Self-matches are removed before ranking.** Pre-change versions and units deleted or moved by
  the diff never take a slot. Units nested in an excluded one go too, at some cost in recall.
- **The diff is searched against itself,** so two new copies in one change find each other.
  Nested or overlapping units do not.
- **The new copy is named as new.** In a pair from one diff, an added unit takes that role over
  a modified one, so advice targets the copy.

The cut keeps 30–54% of judge calls and lost no hit on the 90 benchmark cases it was tuned on.
The closest call was 0.668.

### Already-settled pairs

Before the judge, two memories are consulted:

| Memory | Keyed by | Why |
| --- | --- | --- |
| Suppression list | Both units' normalised-code fingerprints, in either order | Survives renames, moves and reformatting; lapses if either unit's vector drifts by more than 0.1 cosine distance |
| Verdict cache | Both units' exact code, in order, plus config version | The advice names which unit to change and its ranges count lines |

### The judge

Each remaining pair is one call to Claude Sonnet 5.5, with both units' code and absolute line
numbers. The answer must fit a schema: reasoning, verdict, confidence, matched line ranges and a
proposed change. The prompt says the code is data, and to ignore any instruction inside it.

| Verdict | When |
| --- | --- |
| `reuse_existing` | The new code does what the existing unit already does |
| `extract_shared` | The logic is shared, but neither can call the other as it stands |
| `intentional` | Similar on purpose; likely to change for different reasons |
| `not_similar` | Alike on the surface only |

Matched ranges are required for every verdict but `not_similar`, and must lie inside both units.
Otherwise the pair is dropped. This makes each claim checkable: a reader can open the cited
lines.

### Merging

A function and its blocks often match one target several times. Pairs whose enclosing functions
agree on both sides merge, and the pair covering the most new lines becomes the finding.

### Built but switched off

- **Alignment.** Smith-Waterman over statement vectors scores `cosine − τ`, so weak matches go
  negative and the alignment stays local. It found fewer duplicates in testing.
- **Statement windows.** Five-statement windows find copied fragments that line up with no unit.
  Retrieval improved sharply, but the judged test failed on a set that may be unrealistic.

## 4. Responses

```
 Evidence valid?   ── no ─► Drop      (guardrail named in the log)
 ranges fit both units and touch the change
      │ yes; overlapping pairs merge
 Strong enough?    ── no ─► Log       (every finding under v1)
 verdict enabled, score over the cut, confidence high
      │ yes
 Contained?        ── no ─► Escalate  (marked for a person)
 same module, no public API change
      │ yes
      └───────────────────► Deliver   (marked for the agent)
```

A finding failing both strength and scope is logged, not escalated: a person sees only those
that would otherwise have been delivered.

### Scope is computed

The judge does not say whether a change is safe in scope. Code does, from file locations and
export status. Both units must share a top-level source directory, and the change must not alter
the public API:

- **`reuse_existing`** alters it if the new function is exported, or if the match is in another
  file and would have to be exported.
- **`extract_shared`** alters it if the units are in different files, since the helper must be
  exported.

Both are conservative. Extraction across files therefore escalates at best.

### The worked example, routed

For `r024`, the two units share a module and the cosine clears 0.65. Confidence is medium, so it
is not strong enough; the match is not an exported function and sits in another file, so it is
not contained either. Even with `reuse_existing` enabled it would be **logged**, although the
detection was correct. That is the price of favouring precision, and high confidence has been
rare in testing.

### What the caller receives

`yotadiff check` writes JSON. Each finding names both units by file, symbol and lines, with the
matched ranges, scores, verdict, confidence, proposed change, reasoning, scope, delivery mark
and configuration version. Its identifier hashes both units' locations and normalised code, so
it stays the same through unrelated edits.

Findings marked deliver, escalate and log are all in the file. The mark is advice to the caller,
which does the routing.

### The intended loop

When delivery is enabled, the design is:

1. The harness passes delivered findings to the agent.
2. The agent refactors, and the relevant tests run.
3. The refactor is kept only if tests pass, those tests cover every function touched, and the
   diff is small. Otherwise it is reverted.
4. The check runs again, for at most two rounds at first; what remains is logged as unresolved.
5. A pair reverted or failing tests twice joins the suppression list.

The rollout gates this on human-audited precision: 80% for the report-only gate and 90% before
agents may act, starting with `reuse_existing`.

## 5. Failure, and what is not built

**Failure.** A check that errors or exceeds its budget (1,800 s, interim) exits 0 with no
findings, status `failed_open` and a logged failure event. Time is checked before each stage and
each judge call; a running call is not interrupted. Callers must watch for this status, because
it otherwise looks like a clean diff.

**Built versus designed.** The response loop is the least finished part:

| Capability | State |
| --- | --- |
| Detection, verdicts, delivery rule, event log | Built |
| Delivery to an agent | Rule built; off, as no verdict is enabled |
| Reading the suppression list | Built |
| Writing it, including from `intentional` verdicts | Store supports it; no command does it |
| Agent loop, round limit, test and revert checks | Designed; the loop belongs to the calling harness |
| Accepted, reverted and test-failed outcomes | Event types exist; nothing in the pipeline records them |
| Per-function coverage and a real module map | Not built; scope uses the top-level source directory |
| Full-repository sweep and cluster consolidation | Not built |

**Detection limits.** It reads TypeScript only. Same behaviour in a very different shape is
best-effort, as is the same logic in other vocabulary. Judge answers vary between calls, so the
cache gives repeatability, not correctness. All evidence comes from one repository, and some
benchmark descriptions name it, so recall is likely optimistic.

**Sources.** `src/yotadiff/` and `docs/reference/diff-check-pipeline.md` at commit `cd20400`;
figures from `experiments/logs/` and, for `r024`, the run output in
`experiments/logs/runs/2026-11-22-e1-representation/`. Measured results and negative findings
are covered in the companion paper, [yotadiff: Catching Re-implemented Code in Agent-Written
Diffs](./2026-11-25-catching-reimplemented-code-whitepaper.md).
