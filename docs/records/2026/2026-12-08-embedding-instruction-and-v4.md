---
kind: record
date: 2026-12-08
status: current
---

# The embedding instruction in the product, and config v4

**Date:** 2026-12-08 · **Status:** steps 1 and 2 merged into `main` (PR #61, `2b3d4aa`);
steps 3 and 4 done on branch `feat/config-v4`, not yet merged; no release tag yet.

The [instruction experiment](../../../experiments/logs/2026-12-07-e4-embedding-instruction.md)
showed that a task instruction in front of every text Qwen3-Embedding embeds leaves the judge
fewer pairs at no lost hit, and the user adopted it on 2026-12-07. Only an experiment wrapper
could add it. This work built it into the product and shipped a config that uses it, with a
cut chosen on a run of the built code by a rule written before the run.

How it works now: the [configuration reference](../../reference/configuration.md)
(`embedding_instruction`, `v4` under Versions, Known gaps), the
[pipeline reference](../../reference/diff-check-pipeline.md) (the Hugging Face embedder, the
composition root) and [ADR-0022](../../decisions/0022-index-builds-on-demand-under-a-lock.md)'s
amendment of 2026-12-08 (the embedder's identity covers the instruction). This record holds
what was built, in what order, and what was decided on the way.

## What was built

| Step | Branch | Commit | What |
|---|---|---|---|
| 1 | `feat/feed-embedding-instruction` | `4c922ff` | `Config.embedding_instruction` (empty by default; refused when only whitespace, with `alignment_enabled` and with `voyage-code-3`; not an override a file that `extends` may set). `ModelSpec.instruction_format` (Qwen3 only: `Instruct: {task}\nQuery:`), `instruction_prefix`, `HuggingFaceEmbedder(…, instruction=)` joining format and text before it tokenises, `identity_of(…, instruction=)` adding `+instruct-<sha16>` only when the instruction is not empty, `embed_nodes` refused. `pipeline._embedder_adapter` hands the instruction to the factory, the identity and the readiness check, and refuses an embedder whose identity lacks it. ADR-0022 amended. No shipped config set the field. |
| 2 | `feat/feed-embedding-instruction` | `042449a`, `ec96589` | The cut pre-registered: [cut entry](../../../experiments/logs/2026-12-08-phase1-v4-cut.md) (Question, Arms, Dataset snapshot, Config, hashes of scripts and inputs), `experiments/v4_cut.py` (`capture`, `score` with the reproduction check, `confirm`), two candidate configs; `fragment_retrieval.py` and `floor_search.py` pass the instruction to the adapter they build. Review fixes. |
| 3 | `feat/config-v4` | not yet | The run: captures through `pipeline.make_embedder` reproduced the experiment's instructed captures exactly (cosine drift 0.0) on all four rule datasets; the rule gave 0.70 (lowest of 259 cosine-route hits, reimpl-v2's `r046`, at 0.714: margin 0.014; 29% fewer pairs than `v3` at 0.65); a 30-case judged reimpl-v2 run (33 minutes) replayed at 0.70 kept every hit of 0.65 and cut judge calls from 348 to 225. Metrics and Decision in the entry. `src/toki/configs/v4.toml` (v3 plus the instruction and the cut), pinned in `tests/test_cli.py`; this repository's `.toki/config.toml` extends `v4`, and `toki check` under it built a new index and ran. |
| 4 | `feat/config-v4` | not yet | The guides, README, docs index and public site tell a Python repository `toki setup --config v4`; the configuration guide's example cuts `v5`; backlog follow-ups; this record. |

Tests: `tests/test_model.py` (the field, its refusals, `OVERRIDABLE_KEYS` and `extends`),
`tests/test_embed.py` (today's identity of Qwen3 on `cpu` and `cuda` pinned byte for byte;
the joined string, token counts and the suffix with a stub tokenizer; one `models` test that
the adapter's vectors, identity and counts equal the experiment wrapper's on two texts in no
dataset), the pipeline's identity, build key and readiness, `tests/test_v4_cut.py`, and the
shipped-config tests in `tests/test_cli.py` and `tests/test_repo_config.py`.

## Decisions taken along the way

- **The wording in `Config`, the format in the model's `ModelSpec`.** The format belongs to
  the model and the wording is what an experiment chose. The whole prefix in `Config` was
  rejected (an escaped newline a user can get wrong), and so was everything in `ModelSpec`,
  which would have changed v1–v3's vectors under their old versions (N4).
- **An amendment to ADR-0022, not a new ADR.** The instruction changes every vector, but only
  under a new config version; going back is using `v3` again. The amendment adds the
  instruction to what decision 1 says the identity covers, and says an empty one leaves the
  identity as it was.
- **The cut's rule committed and merged before any run.** Reproduce the experiment's captures
  through the built adapter, else stop; then the highest round cut keeping every cosine-route
  hit of reimpl-v1, reimpl-v2, partial-v1 and partial-toki-v1 with a margin of at least 0.01;
  then one judged run that may only step it down. Retrieval only, and judged runs on all four
  sets, were the alternatives.
- **`v4` is not the default.** `v2` stays the default for TypeScript; the guides and site tell a
  Python repository `toki setup --config v4` in place of `v3`.
- **The experiment wrapper is kept.** `experiments/instructed_embedder.py` is the frozen,
  hash-cited code of the instruction experiment, and `src/` may not import `experiments`
  (ADR-0002), so the adapter copies its format and suffix, and a test holds them equal.
- **Alignment with an instruction is refused, not built.** `embed_nodes`' spans are offsets
  into the bare text.

## Changes from the plan

- Steps 1 and 2 ran on one branch, `feat/feed-embedding-instruction`, as one pull request, in
  place of a branch each; steps 3 and 4 run on one branch, `feat/config-v4`.
- Step 2 came to about 1010 changed lines, over the session size; it was not split, so the
  pre-registration landed as one piece.
- The judged confirmation did not test the margin: `r046`, the case that sets the cut, was
  not a judged hit in that run.

## What is left

- A release tag: a toki installed from `v0.2.0` has neither `v3` nor `v4`. The user's decision.
- The margin on `r046` read on a judged hit — [backlog entry](../../backlog.md#v4s-cut-rests-on-retrieval-for-the-case-that-sets-it)
- The sweep's settings under the instruction — [backlog entry](../../backlog.md#the-sweeps-cut-under-the-embedding-instruction)
- Alignment with an instruction — [backlog entry](../../backlog.md#alignment-under-an-embedding-instruction)
- Which models take an instruction, in one place — [backlog entry](../../backlog.md#which-models-take-an-instruction-is-known-in-two-places)
- A Python re-implementation set, whose trigger `v4` met — [backlog entry](../../backlog.md#a-re-implementation-set-for-python)
- A set of the same behaviour in different words — [backlog entry](../../backlog.md#a-test-set-of-same-behaviour-in-different-words)
