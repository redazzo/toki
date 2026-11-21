# Review & Architecture Evolution Report: Yotamake Diff-Driven Similar-Function Detection

**Date:** November 21, 2026  
**Subject:** Technical Review & Architectural Recommendations for *Yotamake: Diff-Driven Similar-Function Detection (Nov 20, 2026)*

---

## 1. Executive Summary & Utility Assessment

The original Yotamake specification is well-scoped, pragmatic, and targets a genuine pain point in agentic software development: coding agents lack repo-wide awareness and routinely re-implement existing helpers.

* **Likely Utility (As Written):** **High** for function-level `reuse_existing` within a single module. That core loop is a bounded RAG pipeline (tree-sitter chunking + embeddings + kNN + LLM judge) backed by strong operational guardrails, and it will reliably catch reinvented utilities without destabilizing the codebase.
* **Where It Will Stall:** Pushing beyond function-level `reuse_existing` exposes four bottlenecks in the current design: noisy raw AST sub-block indexing, an unproven custom alignment layer (Stage 6), context-blind LLM judging, and rigid test-coverage/scope constraints that limit `extract_shared` and cross-module consolidation.
* **Strategic Direction:** Because function-level clone detection is largely solved, Yotamake's differentiation should focus on **fragment-level localization**, **Type-4 (algorithmic) clone detection**, and a **persistent cross-module refactoring feed**. Achieving this requires shifting from a stateless diff-checker to a **dual-representation index backed by a persistent Duplication Graph**.

---

## 2. Review of the Original Specification

### Strengths to Preserve
* **Post-write diff checking over pre-write tools:** Rejecting a pre-write `find_similar` tool is the right decision. Real code embeds far more reliably than stated intent, and agents do not reliably invoke discovery tools before writing code.
* **Precision-first philosophy:** Treating forced bad abstractions as more expensive than missed duplicates is essential for maintaining developer and agent trust.
* **Deterministic guardrails:** Computing module scope and export status deterministically—rather than relying on the LLM judge—paired with content-hash suppression (F10), round limits, and fail-open behavior makes CI integration safe.
* **Operational edge cases:** Excluding pre-change versions of modified functions and comparing new units within the same diff against each other (F3) eliminates Day-1 self-match noise.
* **Realistic evaluation:** Seeding the target repository with 30–50 agent-reimplemented functions provides a far more accurate recall signal than academic benchmarks like POJ-104.

### Key Friction Points & Risks
| Area | Risk / Limitation | Impact |
| --- | --- | --- |
| **Stage 6 (Smith-Waterman)** | Deriving calibrated per-node embeddings and tuning gap penalties across languages is an unproven research problem. | High engineering cost with low ROI; breaks on statement reordering. |
| **Raw AST Sub-Blocks (F1)** | Indexing every loop and conditional body floods the index with generic boilerplate. | Lowers retrieval precision and starves the judge of surrounding context. |
| **Judge Context Blindness** | Showing only two code bodies makes it difficult to separate accidental structural similarity (e.g., two CRUD handlers) from true duplication. | Either triggers premature abstraction or forces thresholds so high the tool rarely fires. |
| **Retrieval Representation** | Concatenating hand-rolled structural counts onto dated UniXcoder vectors can degrade cosine similarity. | Weaker recall than modern code embeddings paired with lexical (BM25) search. |
| **Coverage & Scope Limits** | Requiring full existing test coverage on every touched function and banning cross-module edits turns most `extract_shared` findings into no-ops. | Caps the system's impact to simple same-module helper swaps. |

---

## 3. Upgraded Architecture: Fragment & Type-4 Detection

To move beyond function-level RAG without incurring the complexity of PDG/GNN pipelines or custom sequence alignment, the detection pipeline should adopt three core upgrades.

### 3.1 Fragment Detection: Semantic Slicing + Late Interaction
1. **Complexity-Gated Semantic Slicing (Replaces Raw AST Sub-Blocks):**
   * Rather than indexing every loop and conditional (F1), filter functions by complexity (e.g., $> 15$ statements or cyclomatic complexity $\ge 4$).
   * At index time (and on diff units), use a fast, low-cost model to partition complex functions into **coherent logical slices**, each tagged with its line range, inputs read, and outputs produced (e.g., *"lines 18–34: parse and normalize headers"*, *"lines 35–52: retry fetch with exponential backoff"*).
2. **Statement-Level MaxSim (Replaces Stage 6 Smith-Waterman):**
   * Represent functions as sequences of contextualized *statement-level* embeddings rather than fine-grained AST node vectors.
   * Score candidate pairs using **MaxSim** (maximum cosine similarity for each diff statement against the target function) and extract the highest-scoring contiguous line spans.
   * *Advantage:* Naturally localizes partial overlaps inside larger functions, tolerates statement reordering, and eliminates brittle gap-penalty tuning while avoiding $O(n \times m)$ alignment calibration issues.

### 3.2 Type-4 Detection: Canonical Behavioral IR
1. **Behavioral Spec Generation:**
   * At index time and on diff units, generate a concise, syntax-agnostic **Behavioral Spec** for each function or logical slice covering:
     * Input/output types and invariants.
     * Core algorithm and state transitions (with domain-specific variable names stripped).
     * Edge cases and failure modes.
2. **Dual-Index Hybrid Retrieval:**
   * Maintain two vector spaces per unit: **Raw Code** (catches Type-1/2/3 clones) and **Behavioral Spec** (catches Type-4 clones such as iterative vs. recursive implementations).
   * Pair vector retrieval with a lightweight **BM25 lexical index** over identifiers, imports, and API calls, merging candidates via Reciprocal Rank Fusion before passing the top-$k$ shortlist to the judge.
3. **Optional Differential Verification:**
   * For high-value Type-4 matches where static confidence is lower, run an optional sandbox step that generates 5–10 differential I/O test cases to verify behavioral equivalence before promoting the finding.

### 3.3 Context-Aware LLM Judging
Upgrade the judge input beyond isolated code snippets by supplying:
* Full function bodies, file paths, and module/directory boundaries.
* Surrounding imports, class/module signatures, and brief call-site context.
* An explicit rubric instructing the judge to return `intentional` whenever two units serve distinct business domains likely to diverge, even if their current implementations appear structurally identical.

---

## 4. The Cross-Module Refactoring Feed

Instead of relegating cross-module duplication to manual escalations and a separate periodic sweep (F11), the diff-checker should continuously maintain a **persistent Duplication Graph** that emits enriched refactoring jobs.

### 4.1 Persistent Duplication Graph
* **Nodes:** Content-hashed functions and logical slices (surviving file moves and renames, consistent with F10).
* **Edges:** Verified matches annotated with clone type (Type-1–4), matched line ranges, similarity scores, and judge verdicts.
* **Immediate Clustering:** Every diff-check upserts edges into the graph, immediately surfacing when a new diff creates a 3rd or 4th cross-module copy—solving the pre-Phase 4 `consolidate_cluster` gap without waiting for a full-repo sweep.

### 4.2 Deterministic Architectural Enrichment
Raw similarity alerts are insufficient to drive safe cross-module refactors. Each event emitted to the feed should be deterministically enriched with:
* **Target Extraction Layer:** Computed from the repository's import/dependency graph (the lowest common upstream module where a shared helper can reside without creating circular dependencies).
* **Blast Radius & Coverage:** Fan-in count, exported/public-API status, and current test coverage for every node in the cluster.
* **Git History Signal (Co-Change vs. Divergence):** Boost priority when duplicated units are historically modified in the same commits or bug fixes; auto-downgrade toward `intentional` when they evolve independently over time.

### 4.3 Two-Track Execution Model
| Track | Trigger | Scope | Action |
| --- | --- | --- | --- |
| **Inline Agent Loop** | Every diff | Same-module `reuse_existing` (functions or clean fragments) | Agent refactors inline, verified by tests (max 2 rounds). |
| **Cross-Module Feed** | Diff creates or updates a cross-module cluster | Cross-module fragments, Type-4 clusters, `extract_shared`, `consolidate_cluster` | Upserts Duplication Graph; emits enriched refactoring job when cluster crosses threshold (e.g., $\ge 3$ instances or $\ge 2$ high-complexity Type-4 matches with a clean shared dependency target). |

### 4.4 Illustrative Cross-Module Feed Payload
```json
{
  "event_id": "cmf-20261121-0014",
  "cluster_id": "cls-retry-backoff-09",
  "trigger_diff": "pr-482",
  "clone_type": "type_4_fragment",
  "action": "consolidate_cluster",
  "members": [
    {
      "content_hash": "sha256:8f3a...",
      "file": "src/billing/client.ts",
      "symbol": "chargeInvoice",
      "lines": [42, 68],
      "coverage_pct": 88,
      "exported": false
    },
    {
      "content_hash": "sha256:2c91...",
      "file": "src/sync/webhook.ts",
      "symbol": "deliverPayload",
      "lines": [15, 44],
      "coverage_pct": 62,
      "exported": false
    },
    {
      "content_hash": "sha256:7d04...",
      "file": "src/ingest/fetcher.ts",
      "symbol": "pullBatch",
      "lines": [90, 114],
      "coverage_pct": 95,
      "exported": false
    }
  ],
  "architecture": {
    "recommended_target_module": "src/core/http/retry.ts",
    "circular_dependency_risk": false,
    "public_api_impact": false,
    "git_co_change_score": 0.74
  },
  "behavioral_spec": "Executes an async operation up to N times on transient 5xx/network errors using exponential backoff with jitter; throws last error on exhaustion.",
  "proposed_abstraction": "Extract withRetry<T>(fn, options) into src/core/http/retry.ts and replace inline retry loops across all 3 call sites."
}
```

---

## 5. Recommended Implementation Roadmap

1. **Phase 1 — Hybrid Function-Level Baseline (Report-Only):**
   * Implement tree-sitter function extraction, modern code embeddings + BM25 hybrid retrieval, and context-aware LLM judging.
   * Validate recall using the 30–50 seeded-agent benchmark on the target repo (skipping POJ-104) and tune thresholds to $\ge 80\%$ audited precision.
2. **Phase 2 — Inline `reuse_existing` Loop:**
   * Enable automated same-module `reuse_existing` refactoring with strict test, diff-size, and 2-round guardrails.
3. **Phase 3 — Semantic Slicing & Dual-Index Type-4 Retrieval:**
   * Add complexity-gated logical slicing, Behavioral Spec generation, dual-index querying, and statement-level MaxSim localization.
4. **Phase 4 — Persistent Duplication Graph & Cross-Module Feed:**
   * Deploy the persistent graph, dependency-graph router, git co-change scoring, and event-driven feed to power background refactoring agents or human-triaged consolidation PRs.
   * Optionally add on-the-fly characterization test generation to safely relax the existing-coverage bottleneck during automated cross-module extraction.