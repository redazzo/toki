---
kind: reference
status: current
updated: 2026-11-22
owns: [configuration, config-fields, config-toml-format]
---

# Configuration

The one versioned configuration (N4): `Config` in `src/yotadiff/model/config.py`, every
field, its default, the stage that reads it, and the TOML file the command line reads it
from. How the stages use the values is in the
[pipeline reference](./diff-check-pipeline.md); why each exists is in the
[spec](../specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md).

## Versions

Every setting that changes the check's output is a `Config` field, and a changed value
needs a new `version` (N4). The version keys what is tied to one configuration:

- the **vector transform**, fitted once per version on the first index build and reused by
  every later build under that version (refitting would move every vector and threshold);
- the **verdict cache**, keyed by the pair's verdict key (both units' exact code, in
  direction) and version;
- the **index**: `check` fails open unless the index was built under its version;
- every **event** and **finding**, which carry `config_version`.

`config/v0.toml` holds the prototype defaults, the same values as `Config(version="v0")`
(a test checks they agree), so the code's defaults can change without silently changing
`v0`. Phase 0's experiments (E1-E4) replace them with `v1`; each `v1` setting will cite the
experiment that chose it.

## The TOML file

`yotadiff index` and `yotadiff check` take `--config FILE`; without it they use the
built-in `v0`. The file is flat: each key is a `Config` field name, at the top level.
`version` is required; any other key left out takes its default.

```toml
version = "v1"
representation = "normalised"
embedding_threshold = 0.42
enabled_verdicts = ["reuse_existing"]
```

- Lists (`exclude_globs`, `source_roots`, `enabled_verdicts`) are TOML arrays.
- Enum fields take their value as a string (`representation`, `transform`, and each
  verdict name in `enabled_verdicts`).
- A float field accepts an integer (`gap_open = 1`); an integer or float field rejects a
  boolean.
- An unknown key, a value of the wrong type, an unknown enum value, a file that is not TOML
  or cannot be read, or a value outside its range (below) is a `ConfigError`, and the
  command exits 2.

`config_from_mapping(data)` in `yotadiff.model` does the conversion from plain values, so
experiment runners can build a `Config` the same way; `adapters/files.load_config(path)`
reads the file. `config_to_mapping(config)` is its inverse: every field as plain values
(enums as their values, tuples and frozensets as lists), which the experiment runners record
as a run's full config. How each key is read follows from the field's type hint (`str`, `int`,
`float`, `bool`, a string enum, or a tuple or frozenset of one of those), so a new field
needs no second edit; a hint of another kind is a `ConfigError`.

## Fields

| Field | Default | Read by | What it sets |
|---|---|---|---|
| `version` | (required) | every stage that caches or logs; `pipeline.check` | The configuration's name; must not be blank |
| `min_statements` | `5` | stage 2 `prepare` | F4: a function with fewer statement nodes is dropped (at least 1) |
| `min_block_statements` | `3` | stage 2 `prepare` | F4: a sub-block with fewer statement nodes is dropped (at least 1) |
| `exclude_globs` | see below | stage 2 `prepare`; `build_index` | F4: files matching any glob are dropped (tests, type declarations, generated and vendored code); an index build skips them before reading |
| `source_roots` | `["src"]` | stage 8 `merge_emit` (`module_of`) | F14 fallback: top-level directories skipped when naming a file's module |
| `representation` | `"original"` | stage 3 `embed` (`Representation.texts`) | F5: the code embedded: `original`, `normalised`, or `both` side by side, scored as the mean of the two cosines (E1) |
| `embedding_model` | `"microsoft/unixcoder-base"` | `pipeline` (builds the embedder, checks its `name`) | The embedding model (E4): a model in `hf_embedder.MODELS`, or `voyage-code-3` for the Voyage API (public targets only, ADR-0005; refused with `alignment_enabled`) |
| `transform` | `"whiten"` | stage 3 `fit_transform` | Vector post-processing against cosine inflation: `none`, `mean_centre`, `whiten` |
| `whiten_dims` | `256` | stage 3 `fit_transform` | Principal directions whitening keeps (fewer if the fit spans fewer; at least 1). Under `representation = "both"` it applies to each half, so vectors are twice as wide, both halves cut to the smaller half's count |
| `top_k` | `10` | stage 4 `search` | Candidates kept per unit and level (at least 1) |
| `embedding_threshold` | `0.0` | stage 4 `search`; stage 8 delivery rule | Cosine below which a candidate is dropped, and the delivery rule's embedding score |
| `drift_threshold` | `0.1` | stage 5 `suppress` | Cosine distance past which a suppressed unit has drifted and is judged again (0-2) |
| `alignment_enabled` | `false` | `pipeline` (runs stage 6 or not); stages 7-8 | With it off, the judge supplies matched ranges (F6) and the delivery rule skips the alignment score |
| `alignment_tau` | `0.5` | stage 6 `align` | Match offset τ: an aligned node pair scores cosine − τ (−1 to 1; E3) |
| `gap_open` | `1.0` | stage 6 `align` | Penalty for the first skipped node of a gap (not negative; E3) |
| `gap_extend` | `0.5` | stage 6 `align` | Penalty for each further skipped node (not negative; E3) |
| `alignment_threshold` | `0.0` | stage 8 delivery rule | Minimum alignment score when alignment is enabled |
| `judge_backend` | `"api"` | `pipeline` (builds the judge) | How the judge reaches Claude: `api`, the Anthropic API with a key (`ClaudeJudge`), or `cli`, the `claude` CLI on the user's subscription (`ClaudeCliJudge`, D18), cleared for public targets only ([ADR-0004](../decisions/0004-claude-cli-channel-in-the-package.md)) |
| `judge_model` | `"claude-sonnet-5-5"` | `pipeline` (builds the judge) | The LLM judge's model (D5); the CLI takes the same full name |
| `prompt_version` | `"p1"` | stage 7 `judge`; `pipeline` (builds the judge) | The judge prompt's version; must equal the judge's own |
| `judge_effort` | `"medium"` | `pipeline` (builds the judge) | How hard the judge thinks: `low`, `medium`, `high`, `xhigh` or `max` (`JUDGE_EFFORTS`) |
| `enabled_verdicts` | `[]` | stage 8 delivery rule | Verdicts the delivery rule lets through; only actionable ones (`reuse_existing`, `extract_shared`, `consolidate_cluster`). Empty: report-only, nothing delivered |
| `time_budget_s` | `120.0` | `pipeline.check` | Seconds one check may take, adapter setup included, before it fails open (N2, N6); positive |

The default `exclude_globs` (`DEFAULT_EXCLUDE_GLOBS`): `**/*.test.*`, `**/*.spec.*`,
`**/__tests__/**`, `**/__mocks__/**`, `**/test/**`, `**/tests/**`, `**/fixtures/**`,
`**/*.d.ts`, `**/*.d.mts`, `**/*.d.cts`, `**/node_modules/**`, `**/vendor/**`,
`**/dist/**`, `**/*.generated.*`. `**/` matches any number of directories, none included.

## Known gaps

- The defaults are prototype values. `embedding_threshold` 0.0 keeps every candidate up to
  `top_k`, so every one goes to the judge; `alignment_tau` 0.5 is probably too high (S8
  smoke run: 0.2-0.3 keeps unrelated pairs local); `whiten_dims` 256 splits near-copy blocks
  that differ only in a literal. S15-S18 set them.
- `time_budget_s` 120 is a guess; N2 has no number yet. Phase 0 records seconds per stage
  in each check's output so phase 1 can set it.
