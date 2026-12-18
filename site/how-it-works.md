# How it works

toki turns each function and block into a vector, finds the nearest vectors among the rest of
the codebase, and checks whether runs of statements are a proven copy. Each part does what it
does best: embeddings are cheap, so they search everything; hashes prove a copy whatever the
vectors say; and the coding agent, which can read the whole repository and its history,
decides what each match means. toki itself judges nothing.

## Units

toki compares *units*: functions, and the *sub-blocks* inside them (loops, branches, `try`
and `case` bodies). Comparing sub-blocks finds a copied loop even when the functions around it
differ. Units below a size floor, five statements for a function and three for a sub-block,
are not embedded, because small code is too common to compare usefully; a short function is
still kept for proof. Tests, type declarations and stubs, migrations, and generated, vendored
and built files are dropped.

## Two modes, one comparison

The **diff check** (`toki check`) takes the units that a diff adds or changes and compares each
with every indexed unit of its level, functions with functions and sub-blocks with sub-blocks,
and with the diff's other units. In signal-processing terms it is a cross-correlation: one
signal, the new code, is slid against another, the codebase, to find where they match.

The **sweep** (`toki sweep`) compares every unit in scope with every other unit of its level.
It is an autocorrelation of the codebase against itself, and copies appear as peaks in the
resulting similarity matrix: identical code as exact peaks, near-copies as soft ones.

## The steps of a check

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

1. **Map the diff to units.** A tree-sitter parser reads each changed file and finds the
   functions and sub-blocks that the diff adds or changes.
2. **Prepare.** The size floors and exclusions above are applied, and each unit's statements
   are hashed for proof.
3. **Embed.** A local embedding model, Qwen3-Embedding-0.6B, turns each unit's source text
   into a vector, behind the instruction "Given a piece of code, retrieve code that implements
   the same behaviour". Similar code gives nearby vectors. Nothing leaves your machine at this
   step.
4. **Search.** The vectors are compared with an index of the main branch (FAISS). Each unit
   keeps its ten nearest matches at a cosine of at least 0.70, the cut in the default
   configuration, `v6`.
5. **Suppress.** Pairs on the suppression list are dropped.
6. **Merge and emit.** A function and its sub-blocks often match one target several times;
   such pairs merge into one finding, the proven pair first. On a changed unit, a finding
   stands only where its lines touch a changed line. Every remaining finding is shown, and the
   coding agent decides each one.

## Proven copies

toki also hashes each unit's statements after setting aside names, literals and layout. When
four consecutive statements, of at least 30 syntax nodes, hash to the same value in two
functions, the run is proven a copy, even when the vectors are not close enough to pair the
two. The finding then shows a `proof:` line and the lines of the proven run. A proof is a
fact: it shows that the code was copied, verbatim or renamed, not that sharing it is right.

## Who decides

A cosine says that two pieces look alike, not that one copies the other, and most pairs above
the cut are not copies. toki therefore leaves the decision to the agent that ran the check.
The section that `toki setup` adds directs it to read both sides, check their history with
`git log -L`, and choose `reuse`, `extract` or `keep` with evidence, keeping both unless
changing one and forgetting the other would make the program wrong. It changes nothing
without your approval. [Reading findings](findings.md#deciding-what-to-do) gives the rules.

## Built to stay out of the way

- **The index is built once per commit and reused.** It is built the first time a check or a
  sweep needs it, under a lock. Vectors are cached by text, so a re-index embeds only the code
  that changed. An index is published whole, so a check never reads one that is half built.
- **A check has a time budget**, 30 minutes in `v6`, and once the index
  is built it took 5 to 11 seconds in use.
- **Any error or timeout fails open.** The check prints what it was doing, the reason and the
  fix, and exits 0.

## Why after the code is written, and not before?

A tool that asks "does this already exist?" before code is written must search from a
description, and relies on the agent remembering to ask. Once the code exists, there is real
code to compare, and the check can run every time.

## Further reading

The [toki white paper](https://redazzo.github.io/toki/white-paper.html) describes the system in
full: the design principles, the self-similarity matrix behind the sweep, a worked example on
hono, the evaluation and the limits. The
[experiments report](https://redazzo.github.io/toki/experiments-report.html) covers the 37
experiments behind the shipped configurations; it was written while toki still asked a
language model to judge each pair, and the
[decision to remove the judge](https://github.com/redazzo/toki/blob/main/docs/decisions/0027-findings-are-facts-and-the-caller-decides.md)
explains why it went. The design as built is in the
[architecture reference](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md) and the
[pipeline reference](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md).
