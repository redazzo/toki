# How it works

toki turns each changed function and block into a vector, finds the nearest existing
ones, and asks a language model whether each close pair is a real duplicate. Each part does
what it is good at: embeddings are cheap, so they search everything; the judge is slow but
can reason about intent, so it reads only a shortlist; and fixed rules handle the rest.

## The steps

<ol class="tk-flow" aria-label="The steps, in order">
  <li class="tk-flow-end">diff</li>
  <li><b>1</b> map</li>
  <li><b>2</b> prepare</li>
  <li><b>3</b> embed</li>
  <li><b>4</b> search</li>
  <li><b>5</b> suppress</li>
  <li><b>6</b> judge</li>
  <li><b>7</b> merge</li>
  <li class="tk-flow-end">findings</li>
</ol>

1. **Map the diff to code units.** A parser (tree-sitter) reads each changed file and
   finds the functions and blocks (loops, branches, cases) that the diff touches.
2. **Prepare.** Functions under five statements and blocks under three are dropped, as are
   tests, type declarations, generated and vendored files. Small code is too common to
   compare usefully.
3. **Embed.** Each unit's source text goes to a local embedding model
   (Qwen3-Embedding-0.6B), which turns it into a vector. Similar code gives nearby
   vectors. Nothing leaves your machine in this step.
4. **Search.** The vectors are compared with an index of the main branch (FAISS),
   functions against functions and blocks against blocks. Each unit keeps its ten closest
   matches above a similarity cut. The diff is also searched against itself, so two new
   copies in one change find each other.
5. **Suppress.** Pairs already settled are skipped: those on the suppression list, and
   those the judge has already answered for exactly this code.
6. **Judge.** Each remaining pair goes to Claude with both units' code and line numbers.
   The answer must fit a fixed shape: a verdict, a confidence, the matching line ranges,
   a proposed change and the reasoning. An answer whose line ranges don't fit both units
   is dropped.
7. **Merge and emit.** A function and its blocks often match the same target several
   times; those pairs merge into one finding. Fixed rules then mark each finding `deliver`
   (for the agent), `escalate` (for a person) or `log`. In the shipped configs no verdict
   is enabled for delivery yet, so every finding is marked `log`. `toki check` prints
   every finding but `not_similar` whatever its mark.

## Proven copies

Before the judge, toki also compares hashes of each unit's statements with names, literals
and layout set aside. Equal hashes prove a copy even when the vectors are not close enough
to pair the two. The judge is told about the proof, and the finding shows a `proof:` line.
This is on in the default config, `v2`.

## Scope is computed, not judged

The judge doesn't decide whether a change is safe to make. Code does, from where the files
are and what they export. A finding is "contained" when both units sit in the same module
and the suggested change would not alter the public API. Once delivery is enabled, a
finding strong enough to deliver goes to the agent only when it is contained; otherwise
it is marked for a person.

## Built to stay out of the way

- **The index is built once per commit and reused.** Vectors are cached by text, so a
  re-index embeds only code that changed. An index is published whole, so a check never
  reads a half-built one.
- **A check has a time budget** (30 minutes in the shipped configs, almost all of it for
  judge calls). Verdicts reached before the time runs out are cached, so the next check is
  quicker.
- **Any error or timeout fails open.** The check prints what it was doing, the reason and
  the fix, and exits 0.

## Why after, and not before?

A tool that asks "does this exist?" before code is written has to search from a
description, and relies on the agent remembering to ask. After the code is written, there
is real code to compare, and the check can run every time.

## Further reading

The [toki white paper](https://redazzo.github.io/toki/white-paper.html), still a draft,
tells the whole story: why toki works this way, the sweep that lists the copies a codebase
already has, the evidence so far, and its limits. The
[experiments report](https://redazzo.github.io/toki/experiments-report.html) covers the 37
experiments behind the shipped configs: what was tried, what worked, and what each result
changed. The design as built is in the
[architecture reference](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md) and the
[pipeline reference](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md).
