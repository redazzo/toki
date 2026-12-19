# How it works

toki embeds every function and code block into a dense vector, searches the codebase for its
nearest neighbors, and checks for hash-proven duplicate statement runs. Each layer does what
it's best at: embeddings cheaply search everything, hashes prove exact/renamed copies
regardless of vector distance, and your coding agent—with full repo and git history access—
decides what each match means. toki itself never judges.

## Code units

toki splits code into *units*: named functions and the *sub-blocks* inside them (loops,
branches, `try`, and `case` bodies). Sub-block granularity catches a duplicated loop even
when the enclosing functions are completely different.

Units below a minimum size (5 statements for functions, 3 for sub-blocks) aren't embedded
because tiny fragments match too broadly; short functions are still kept for hash proof.
Tests, type declarations/stubs, migrations, generated code, vendored files, and build
artifacts are excluded.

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
   Functionally similar code lands nearby in vector space. Nothing leaves your machine.
4. **Search:** Queries a FAISS index of the main branch, keeping up to 10 nearest neighbors
   with a cosine score ≥ `0.70` (the `v6` default).
5. **Suppress:** Filters out pairs on the suppression list.
6. **Merge & emit:** Merges overlapping matches (when a function and its sub-blocks hit the
   same target, prioritizing proven pairs). For modified units, keeps only findings whose
   lines intersect a modified line. Emits the rest for your agent to evaluate.

## Hash proof

toki hashes runs of statements after normalizing identifiers, literals, and whitespace. When
four consecutive statements (spanning at least 30 AST nodes) produce identical hashes in two
functions, toki marks the run as a proven duplicate—even if their embeddings aren't close
enough to match. The finding includes a `proof:` line and the exact matched line range. A
proof confirms the code was copied (verbatim or renamed), not that it should be refactored.

## The decision

A cosine score measures vector proximity, not duplication, and most pairs above `0.70` aren't
true clones. That's why toki hands findings to your coding agent. Following the instructions
from `toki setup`, the agent inspects both units, checks `git log -L` for drift, and picks
`reuse`, `extract`, or `keep` with evidence—defaulting to `keep` unless divergence would
cause bugs. Nothing is edited without your approval. See
[Reading findings](findings.md#the-decision-protocol).

## Non-intrusive by design

- **Index once, reuse everywhere.** Indexes build on demand under a file lock on the first
  check or sweep. Vectors are cached by source text so re-indexing only embeds changed code,
  and indexes publish atomically so checks never read a half-built state.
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
  self-similarity matrix, worked hono example, evaluation, and threats to validity.
- [Experiments report](https://redazzo.github.io/toki/experiments-report.html): The 37
  experiments behind the shipped configs (written when toki still used an LLM judge).
- [ADR 0027: Findings are facts and the caller decides](https://github.com/redazzo/toki/blob/main/docs/decisions/0027-findings-are-facts-and-the-caller-decides.md):
  Why we removed the built-in LLM judge.
- [Architecture reference](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md)
  and [Pipeline reference](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md):
  Implementation details.
