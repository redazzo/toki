# How it works

toki embeds every function and code block into a dense vector, searches the codebase for its
nearest neighbors, and checks for proven copies of statement runs. Each layer does what
it's best at: embeddings cheaply search everything, hashes prove exact/renamed copies
regardless of vector distance, and your coding agent—with full repo and git history access—
decides what each match means. toki itself never judges.

## Code units

toki splits code into *units*: named functions and the *sub-blocks* inside them (loops,
branches, `try`, and `case` bodies). Sub-block granularity catches a duplicated loop even
when the enclosing functions are completely different.

![A nine-line TypeScript function, totalInStock, with its five statements numbered. The whole function is a function unit, kept: five statements against a floor of five. Its for loop is a sub-block of three statements, kept. Its if body is a sub-block of two statements, dropped by the noise filter.](assets/figures/units.svg)

*Figure 1. Units. A function yields a function unit, plus a sub-block for each loop, `if` body
and similar construct inside it. The noise filter keeps a function of at least 5 statements
and a sub-block of at least 3.*

Units below a minimum size (5 statements for functions, 3 for sub-blocks) aren't embedded
because tiny fragments match too broadly; short functions are still kept for hash proof.
Tests, type declarations/stubs, migrations, generated code, vendored files, and build
artifacts are excluded.

Each unit then becomes two things (Figure 2). A *vector*, from the local embedding model,
places functionally similar code close together, so units can be compared by cosine. A
*fingerprint*, a SHA-256 hash of the unit's tokens with names numbered and literals replaced
by their type, is identical for any copy that differs only in names, literals, layout and
comments.

![The function from Figure 1 becomes two things. Left, its vector: the embedding model reads the original code behind an instruction and gives 1,024 numbers scaled to unit length, a direction compared with other units by the cosine. Right, its fingerprint: the tokens are normalised, names numbered and literals replaced by their type, and hashed with SHA-256.](assets/figures/vector-and-fingerprint.svg)

*Figure 2. A unit's vector and fingerprint. The vector, computed from the original code, finds
similar units by cosine; the fingerprint, computed from the normalised tokens, matches only a
copy.*

Because the embedding model encodes behaviour, the cosine between two vectors reflects what
code does rather than how it is written (Figure 3); the diff check keeps pairs at or above a
cut of 0.70.

![Top, two functions that give the total value of the items in stock: A with a for loop and an if, B with filter, map and reduce and other names. Bottom left, the units' vectors as arrows at their true angles from A: B at cosine 0.751 inside the cone of the 0.70 cut; D, the same loop shape as A doing another job, at 0.530 outside; an unrelated function C at 0.135. Bottom right, D's code.](assets/figures/similarity-search.svg)

*Figure 3. Similarity search compares what code does. A and B, written differently for the
same task, score 0.751 and clear the 0.70 cut; D, written like A for a different task, scores
0.530 and stays below it. Measured with toki's embedding model and v6's instruction.*

## Two modes, one engine

- **Diff check (`toki check`)** compares each unit added or modified in your diff against
  every indexed unit at the same level (functions vs. functions, blocks vs. blocks) and
  against other units in the diff. In signal-processing terms, it's a cross-correlation:
  sliding new code against the codebase to find matches.
- **Sweep (`toki sweep`)** compares every in-scope unit against every other unit at the same
  level—an autocorrelation of the codebase against itself. Clones show up as peaks in the
  self-similarity matrix: exact copies as sharp peaks, near-duplicates as soft peaks.

## The diff check pipeline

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

1. **Map:** Tree-sitter parses each changed file and extracts added or modified functions and
   sub-blocks.
2. **Prepare:** Applies size thresholds and exclusions, and hashes each unit's statements for
   hash proof.
3. **Embed:** A local model (`Qwen3-Embedding-0.6B`) encodes each unit's source, prefixed
   with: *"Given a piece of code, retrieve code that implements the same behaviour."*
   Functionally similar code lands nearby in vector space. Nothing leaves your machine,
   unless your config names a [hosted embedding service](privacy.md#optional-hosted-embeddings).
4. **Search:** Queries a FAISS index of the commit where your branch left the main branch,
   keeping up to 10 nearest neighbors with a cosine score ≥ `0.70` (the `v6` default).
5. **Suppress:** Filters out pairs on the suppression list.
6. **Merge & emit:** Merges overlapping matches (when a function and its sub-blocks hit the
   same target, prioritizing proven pairs). For modified units, keeps only findings whose
   lines intersect a modified line. Emits the rest for your agent to evaluate.

## Hash proof

toki hashes runs of statements after normalizing identifiers, literals, and whitespace. When
four consecutive statements (spanning at least 30 AST nodes) produce identical hashes in two
functions, toki marks the run as a proven copy—even if their embeddings aren't close
enough to match. The finding includes a `proof:` line and the exact matched line range. A
proof confirms the code was copied (verbatim or renamed), not that it should be refactored.

## The decision

A cosine score measures vector proximity, not duplication, and most pairs above `0.70` aren't
true clones. That's why toki hands findings to your coding agent. Following the decision rules
toki prints after the findings, the agent inspects both units, checks `git log -L` for drift, and picks
`reuse`, `extract`, or `keep` with evidence—defaulting to `keep` unless divergence would
cause bugs. The agent makes the change itself, without asking first. See
[Reading findings](findings.md#the-rules).

## Non-intrusive by design

- **Index once, reuse everywhere.** Indexes are made on demand under a file lock on the first
  check or sweep. Vectors are cached by source text so re-indexing only embeds changed code,
  and indexes publish atomically so checks never read a half-made one.
- **Bounded runtime.** `v6` enforces a 30-minute time budget; once indexed, checks take 5–11
  seconds in practice.
- **Fails open.** On errors or timeouts, `toki check` prints what happened, why, and how to
  fix it, then exits `0`.

## Why check after writing code?

Tools that ask "does this already exist?" *before* coding have to search from a natural
language description—and rely on the agent remembering to ask. Checking *after* code is
written compares real implementations directly and runs automatically on every change.

## Further reading

- [toki white paper](https://redazzo.github.io/toki/white-paper.html): Full system design,
  self-similarity matrix, worked hono example, evaluation, and threats to validity
  (describes toki 0.6.1, when the agent needed your approval for every change).
- [Experiments report](https://redazzo.github.io/toki/experiments-report.html): The 37
  experiments behind the shipped configs (written when toki still used an LLM judge).
- [ADR 0035: Findings are facts, and the caller decides each one](https://github.com/redazzo/toki/blob/main/docs/decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md):
  Why toki has no built-in LLM judge.
- [Architecture reference](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md)
  and [Pipeline reference](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md):
  Implementation details.
