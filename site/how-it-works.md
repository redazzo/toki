# How it works

toki turns each changed function and block into a vector, finds the nearest existing
ones, and checks whether their statements are a proven copy. Each part does what it is good
at: embeddings are cheap, so they search everything; hashes prove a copy whatever the
vectors say; and the coding agent, which can read the whole repository, decides what each
match means. toki itself judges nothing.

## The steps

<ol class="tk-flow" aria-label="The steps, in order">
  <li class="tk-flow-end">diff</li>
  <li><b>1</b> map</li>
  <li><b>2</b> prepare</li>
  <li><b>3</b> embed</li>
  <li><b>4</b> search</li>
  <li><b>5</b> suppress</li>
  <li><b>6</b> merge</li>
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
   matches above a similarity cut (a cosine of 0.70 in the default config, `v6`). The diff
   is also searched against itself, so two new copies in one change find each other.
5. **Suppress.** Pairs on the suppression list are skipped.
6. **Merge and emit.** A function and its blocks often match the same target several
   times; those pairs merge into one finding. Each finding names both units, whole, and
   how it was found: the cosine and the embedding model, or a proof. Every finding is
   shown, and the coding agent decides each one.

## Proven copies

toki also compares hashes of each unit's statements with names, literals and layout set
aside. Equal hashes prove a copy even when the vectors are not close enough to pair the
two, and the finding shows a `proof:` line and the lines of the proven run. A proof is a
fact: it says the code was copied, not that sharing it is right.

## Who decides

A cosine says that two pieces look alike, not that one copies the other, and most pairs
over the cut are not copies. So toki leaves the decision to the agent that asked: the
section `toki setup` adds tells it to read both sides, check their history with
`git log -L`, and choose `reuse`, `extract` or `keep` with evidence, keeping both unless
changing one and forgetting the other would make the program wrong. It changes nothing
without your yes.

## Built to stay out of the way

- **The index is built once per commit and reused.** Vectors are cached by text, so a
  re-index embeds only code that changed. An index is published whole, so a check never
  reads a half-built one.
- **A check has a time budget** (30 minutes in the shipped configs). Once the index is
  built, a check makes no model call but the local embedder's.
- **Any error or timeout fails open.** The check prints what it was doing, the reason and
  the fix, and exits 0.

## Why after, and not before?

A tool that asks "does this exist?" before code is written has to search from a
description, and relies on the agent remembering to ask. After the code is written, there
is real code to compare, and the check can run every time.

## Further reading

The [toki white paper](https://redazzo.github.io/toki/white-paper.html), still a draft,
tells the whole story: why toki works this way, the sweep that lists the
copies a codebase already has, the evidence so far, and its limits. The
[experiments report](https://redazzo.github.io/toki/experiments-report.html) covers the 37
experiments behind the shipped configs: what was tried, what worked, and what each result
changed. Both were written while toki still asked a language model to judge each pair; the
[decision to remove the judge](https://github.com/redazzo/toki/blob/main/docs/decisions/0027-findings-are-facts-and-the-caller-decides.md)
says why it went. The design as built is in the
[architecture reference](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md) and the
[pipeline reference](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md).
