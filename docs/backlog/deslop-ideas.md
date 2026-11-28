---
kind: reference
status: current
updated: 2026-11-26
---

# Ideas from Deslop's source

Analysis behind five backlog entries (2026-11-26). The
[whitepaper](../records/2026/2026-11-24-yotadiff-whitepaper.md) already compares Deslop with
yotadiff as a product; this note covers what its code does that yotadiff might reuse.

**Source read:** [github.com/Nimblesite/Deslop](https://github.com/Nimblesite/Deslop) at commit
`e19f7b3ff5b2` (2026-11-19), MIT licence. Read: the design specs in `docs/specs/`
(`SPEC.md`, `pipeline.md`, `admission.md`, `mcp.md`, `cli.md`) and the code behind
`find-similar` and pair admission in `crates/deslop-core`. Not read: most of the ~185k lines
of Rust. Nothing below was run.

## How Deslop matches code

1. tree-sitter parse; identifiers and literals collapse to one placeholder each
   (`__ident__`, `__literal__`); operators are kept as their own leaves.
2. A bottom-up BLAKE3 Merkle hash on every node, and on every run of 2 to 8 sibling
   statements at every start. Subtrees under 30 nodes (`--min-nodes`) are dropped.
3. Candidate pairs from equal hashes, from MinHash over token 5-grams (128 hashes, 32 bands
   of 4 rows; a token is a normalised node kind), and optionally from embeddings (Ollama,
   cosine at least 0.80).
4. Each pair is admitted or not on its own evidence (fused score at least 0.85; LSH-only
   pairs need Jaccard at least 0.90 and 40 nodes at both ends); clusters are the
   transitive closure of admitted pairs, then cleaned of nested and padded views.

Parse results are stored under the hash of the file's bytes, so an unchanged file is never
re-parsed and a stale entry cannot be addressed.

## Two gaps worth knowing

- **Snippet `find-similar` matches exact hashes only.** `mcp.md` says the snippet path runs an
  LSH and ANN probe. The code (`live/session/queries.rs`,
  `pipeline/session/snippet_matches.rs`) hashes the snippet's subtrees and statement runs and
  looks those hashes up; nothing else. So code not yet written is checked for copies and
  renamed copies, not near-misses. Read from the code, not tested.
- **`--diff --only-changed` keeps any cluster that touches the diff.** That is the same
  behaviour as "A small edit flags duplication that was already there", so Deslop does not
  solve that entry.

## The ideas, by worth

| Idea | Backlog entry | Worth |
|---|---|---|
| Exact normalised hashes on units and statement runs as proof of copying | "Prove copies by normalised hash before the judge" | Highest. Aims at both High entries and at judge cost, deterministic, fits the architecture. |
| Size floor by node count | "A node-count floor instead of a statement count" (under F4) | Moderate, cheap: one experiment arm. Only worth it if the E4 misses are not generator artefacts. |
| Token-shingle Jaccard beside the cosine | "A token-shingle score beside the cosine" | Uncertain. A second signal to tune; worth it only if judge calls or localisation become the bottleneck. |
| Base-version check by fingerprint first | "Compare the base version by fingerprint first" (under the small-edit entry) | Low on its own: a cheap first step for exact cases; edited near-duplicates still need the base embedded. |
| Run Deslop as an adapter for copies and near-copies | "Deslop as an adapter for copies and near-copies" | Low now: a Rust binary, overlapping logic and a new ADR. Revisit if hashes prove useful and more languages are needed. |

## Not taken

- **Keeping operators in normalised code.** yotadiff's `prepare` already keeps keywords and
  punctuation, so `a + b` and `a - b` already differ.
- **Collapsing every identifier to one placeholder.** yotadiff's first-use numbering (`ID1`,
  `ID2`) matches only consistent renames, which is stricter and suits N1.
- **Deslop's cluster rules** (subsumption, straddles, container election, noise filters).
  They exist to report on a whole repository without a judge. yotadiff checks one diff and has
  one.
