---
kind: reference
status: current
updated: 2026-12-13
owns: [configuration, config-fields, config-toml-format]
---

# Configuration

The one versioned configuration (N4): `Config` in `src/toki/model/config.py`, every
field, its default, the stage that reads it, and the TOML file the command line reads it
from. How the stages use the values is in the
[pipeline reference](./diff-check-pipeline.md); why each exists is in the
[spec](../specifications/toki-diff-driven-similar-function-detection.md).

## Versions

Every setting that changes the check's output, or the sweep's
([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md)), is a `Config`
field, and a changed value needs a new `version` (N4). The version keys what is tied to one configuration:

- the **vector transform**, fitted once per version on the first index build and reused by
  every later build under that version (refitting would move every vector and threshold);
- the **verdict cache**, keyed by the pair's verdict key (both units' exact code, file,
  symbol and level, in direction) and `Config.verdict_cache_version`: a JSON list of the
  version and the judge's identity (`prompt_version`, `judge_backend`, `judge_model`,
  `judge_effort`, and whether `alignment_enabled` supplies the ranges). A judge setting changed under one version is
  against the rule, but it misses the cache rather than reusing another judge's verdicts.
  The identity is the configured values, not everything that shapes an answer: the request
  text, the answer schema and the allowed verdicts ride on `prompt_version` (a change to any
  of them needs a new prompt version), and a model alias, or a new snapshot behind a model
  name, is not seen. Events and findings carry only the version, so two judges' findings
  under one version still cannot be told apart: the rule stands;
- the **index**: `check` fails open unless the index was built under its version;
- every **event** and **finding**, which carry `config_version`.

`src/toki/configs/v0.toml` holds the prototype defaults, the same values as `Config(version="v0")`
(a test checks they agree), so the code's defaults can change without silently changing
`v0`. `src/toki/configs/v1.toml` is the phase-1 (report-only) configuration, from phase 0's
experiments. A comment on each setting cites the experiment entry that chose it, or says no
phase-0 experiment tested it; the file owns those citations. A test pins every field it sets.
`src/toki/configs/v2.toml` is `v1` with hash proof on
([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)): `hash_min_nodes = 30`,
`hash_max_pairs = 3` and `prompt_version = "p4"`, set together, so no version has hash pairs
judged by an untold `p1` (ADR-0017 decision 11; `Config` refuses `hash_min_nodes` above 0 with
a prompt version outside `PROOF_TELLING_PROMPTS`); its comments cite the experiment entries
that chose them, and a test pins it as `v1` plus those three. It needs its own index and
starts with an empty verdict cache. Every command runs under `v2` when neither `--config`
nor the repository's own `.toki/config.toml` names another (`--config v1` runs one under
`v1`). `Config`'s own defaults are still `v0`'s values.
`src/toki/configs/v3.toml` is `v2` for TypeScript and Python together, and no command's
default: `v2`'s `exclude_globs` with Python globs appended (listed below), and
`prompt_version = "p5"`, `p4` with no language named (`p5` tells the proof as `p4` does, so
hash proof stays on). Each added glob ends in `.py` or `.pyi`, so `v3` keeps the same
TypeScript files as `v2`; a test pins it as `v2` plus those two changes. Neither change was
chosen by an experiment. Both were checked after, and its comments cite the entries: on
toki's own Python code ([entry](../../experiments/logs/2026-12-07-phase1-python-thresholds.md)),
no added glob drops a source file, the statement floors cut a share of units comparable to
hono's, and `embedding_threshold` 0.65 keeps every hit a cut could lose on a 30-case judged
run (precision 29 of 29); `hash_min_nodes` cuts a different share on Python and, with every
other threshold, stays marked "carried over from TypeScript, not checked on Python". `p5`
against `p4` on hono pairs came out "differs": one pair of 27 flipped on all its calls
([entry](../../experiments/logs/2026-12-07-judge-prompt-p5.md)).
`src/toki/configs/v4.toml` is `v3` with the embedding instruction, and no command's default:
`embedding_instruction` set to the wording the
[instruction experiment](../../experiments/logs/2026-12-07-e4-embedding-instruction.md)
adopted, and `embedding_threshold = 0.70`, chosen under the instruction by a rule written
before the run ([entry](../../experiments/logs/2026-12-08-phase1-v4-cut.md)): captures through
the built adapter reproduced the experiment's exactly, 0.70 is the highest round cut keeping
every cosine-route hit on the four rule datasets with a margin of at least 0.01, and a 30-case
judged run of reimpl-v2 replayed at 0.70 loses no hit of 0.65. It leaves the judge 29% fewer
pairs than `v3` at 0.65 on those datasets; tuned in-sample, on one case on hono. The
instruction changes every vector, so `v4` builds its own index. `top_k`, `hash_max_pairs`,
`drift_threshold` and the sweep's `sweep_near_cut` and `sweep_top_k` were read on plain
vectors and are marked "carried over, not checked under the instruction"; a test pins it as
`v3` plus those two changes.
`src/toki/configs/v5.toml` is `v4` with narrower build and migrations globs, and no command's
default: `v4`'s `**/build/**/*.py` dropped a package named `build` (pypa/build's whole
`src/build/`) and `**/migrations/**/*.py` a framework's own migration code
(`django/db/migrations/`). `v5` drops only setuptools' output (`**/build/lib/**/*.py`,
`**/build/lib.*/**/*.py`, `**/build/bdist.*/**/*.py`), Django's numbered migrations
(`**/migrations/0*.py`; a glob has no character classes, so an unpadded name such as
`1_auto.py` or a number from 1000 up stays indexed) and Flask-Migrate's Alembic folder
(`**/migrations/versions/**/*.py`; Alembic's own default, `alembic/versions/`, is dropped by
neither `v4` nor `v5`). Each matches only paths the glob it replaces matched, so
`v5` keeps every file `v4` keeps. A glob check on toki, pypa/build, redis-py and django
([entry](../../experiments/logs/2026-12-10-phase1-v5-globs.md)) found every file it newly keeps to
be source or an empty `__init__.py`; the Flask-Migrate and setuptools globs matched no file there.
A test pins it as `v4` with those globs replaced. It shares no index with `v4`, since the
version names the index.

The six files are in `src/toki/configs/`, inside the package, so a built wheel holds them
and an installed toki finds them with no checkout.
How to cut a new version is the [configuration guide](../guides/changing-the-configuration.md).

## The TOML file

`toki check`, `toki history`, `toki index` and `toki sweep` take `--config`, a global option
given before the command or after it, with either of:

- **a shipped config's name** (`--config v2`): a value with no directory part and no `.toml`
  ending. An unknown name is a bad config (exit code 2), and the message lists the names
  shipped;
- **the path of a TOML file** (`--config ./my.toml`, `--config path/to/v3.toml`): any other
  value.

Without `--config` they use the repository's own config, `.toki/config.toml` at the top of
its working tree, when it has one ([below](#the-repositorys-own-config)), else the shipped
`v2` (`DEFAULT_CONFIG` in `cli.py`); `cli._config_of` chooses, and `cli.py` builds the one
`Config` (N4). `toki check` fails open on a bad config instead of exiting 2, and its
`run.json` records the config's source (the shipped name or the file's path), or the
`--config` value given when it could not be read. `files.read_config` in
`adapters/files.py` reads a `--config` value. The file is flat: each key is a `Config` field
name, at the top level. `version` is required, unless the file `extends` a shipped config;
any other key left out takes its default.

```toml
version = "v1"
representation = "normalised"
embedding_threshold = 0.42
enabled_verdicts = ["reuse_existing"]
```

- Lists (`exclude_globs`, `source_roots`, `enabled_verdicts`) are TOML arrays.
- Enum fields take their value as a string (`representation`, `transform`,
  `judge_backend`, `module_map`, and each verdict name in `enabled_verdicts`).
- A float field accepts an integer (`gap_open = 1`); an integer or float field rejects a
  boolean.
- An unknown key, a value of the wrong type, an unknown enum value, a file that is not TOML
  or cannot be read, or a value outside its range (below) is a `ConfigError`, and the
  command exits 2. The message starts with the file's path and names the key and what is
  accepted: an enum's values, the near spelling of an unknown key (`did you mean
  source_roots for sorce_roots?`), or every key when none is near. So is `windows_enabled` or `window_threshold`: statement windows are
  removed ([ADR-0016](../decisions/0016-no-statement-windows.md)), and a file that still sets
  either key is refused as unknown.

### The repository's own config

A repository keeps its own settings in `.toki/config.toml`, at the top of its working tree
([ADR-0021](../decisions/0021-command-line-for-everyday-use.md), decision 8). It names the
shipped config it builds on with `extends`, and sets keys on top of it. `toki setup` writes
one with `extends` and the `source_roots` it finds, after a yes, and keeps one already there
([pipeline reference](./diff-check-pipeline.md#composition-pipelinepy-and-clipy)):

```toml
extends = "v2"
source_roots = ["lib", "packages"]
judge_backend = "api"
```

With no `version` of its own, it may set only the keys that cannot make a stored index, a
fitted transform or a cached verdict wrong (`OVERRIDABLE_KEYS` in `model/config.py`):

| Key | Why it is safe under the shipped version |
|---|---|
| `source_roots` | Read after the build: modules (the fallback map), the order of hash-pair candidates, the sweep's scope |
| `judge_backend` | In `verdict_cache_version`: a changed backend misses the cache instead of reusing another backend's verdicts |
| `time_budget_s` | Bounds one check's time |
| `sweep_judge_budget` | Bounds one sweep's judge calls |
| `mirror_roots` | Read only by the families stage, after the judge ([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md)) |

Any other key needs a `version` of its own in the file (such as `version = "v2-shop"`), and
the error says so; a version of a shipped config (`v0` to `v5`) is refused there, since
its index, transform and verdicts would be shared with a different set of values. With its
own version the file may set any key, and gets its own index and verdict cache.

The keys it sets under the shipped version still change what a run reports, so they are its
**overrides**: each one whose value differs from the shipped config's, spelled as
`config_to_mapping` spells it. `toki check` records them as `config_overrides` in `run.json`
and in the findings document, `toki sweep` in its report (after `config_version`; `{}` for
none), and `toki history` counts the runs of one version and one set of overrides together
(`model.overrides_id`, a short hash of them; the [pipeline reference](./diff-check-pipeline.md)
says how). `extends` works in any file `--config` names too; a file without it is read as
above, except that a shipped config's version is refused there too unless the file holds
exactly that config's values (a copy of `v2.toml` is `v2`): the error names the file and says
to use `extends` or a version of its own. `files.load_config`, which `experiments/` uses,
reads any version. `files.repository_config(root)` reads the repository's file and
`model.resolve_config` applies the rules; a bad `extends` (not a shipped config's name) is a
`ConfigError` like any other.

A `[repository]` table says what toki needs to know of the repository rather than of the
check, so it is no part of `Config`, sets no override and changes no version. Its one key,
`main`, names the main branch every command uses when `--main` is not given, ahead of the
branch found from `origin/HEAD`, `main` or `master`. `toki setup --main BRANCH` writes it in
the file it creates (a branch found without `--main` is found again, so it is not saved):

```toml
[repository]
main = "develop"
```

It is read from the repository's own file whatever config `--config` names
(`files.repository_main`, which `cli.py` calls;
[ADR-0023](../decisions/0023-setup-saves-the-main-branch.md)); a table with another key, or
a value that is not a non-empty string, is a `ConfigError` naming it.

### Reading in code

`config_from_mapping(data)` in `toki.model` does the conversion from plain values, so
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
| `min_statements` | `5` | stage 2 `prepare`; the sweep's `group` stage (scope) | F4: a function with fewer statement nodes is dropped (at least 1) |
| `min_block_statements` | `3` | stage 2 `prepare`; the sweep's `group` stage (scope) | F4: a sub-block with fewer statement nodes is dropped (at least 1) |
| `exclude_globs` | see below | stage 2 `prepare`; `build_index`; the sweep's `group` stage (scope) | F4: files matching any glob are dropped (tests, type declarations, generated and vendored code); an index build skips them before reading |
| `source_roots` | `["src"]` | stage 8 `merge_emit` (the fallback module map); `module_map.read_module_map`; the sweep's `group` stage (scope); `commands.py` (its warning) | F14 fallback: directories skipped when naming a file's module, matched from the top of the path (a root may have several segments, such as `src/toki`; of the roots that match, the longest is skipped; leading and trailing slashes are ignored), for every file the module map does not claim; the sweep matches them at any depth (`under_root`), and `toki check` warns, and `toki status` reports a problem, when no file of the work checked is under one at any depth, or none under them is a file toki parses that `exclude_globs` keeps; when toki parses some and `exclude_globs` drops them all, it names the globs that drop them, with a count each (every file's globs when no file outside the roots is parseable, and the `source_roots` advice beside them when one is) |
| `callback_blocks` | `false` | stage 1 `map_units` (through `pipeline.check`) and stage 2 `prepare`; the sweep's `group` stage (scope); `pipeline.parse_at` (the index build, and so its `units_parsed` count) | Keep the sub-blocks of anonymous callbacks' bodies (`callback@<n>`, TypeScript), which the parser always emits: embedded, searched and hashed like other sub-blocks, so a copy pasted into a callback is seen. Off in every shipped config: its effect on precision is unmeasured ([backlog](../backlog.md#copies-nested-in-a-closure)) |
| `representation` | `"original"` | stage 3 `embed` (`Representation.texts`) | F5: the code embedded: `original`, `normalised`, or `both` side by side, scored as the mean of the two cosines (E1) |
| `hash_min_nodes` | `0` | stages 2 `prepare` and 4 `search` | Hash proof ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)): named nodes a run of 4 statements needs to be hashed and paired by hash, and a unit under F4's floor kept hash-only for such a run (not negative). `0` turns hash proof off; `v2` sets 30. Above 0 it needs a `prompt_version` that tells the judge the proof (`PROOF_TELLING_PROMPTS` in `model/config.py`: `p4`, `p5`, `p6`), else `ConfigError` |
| `hash_max_pairs` | `3` | stage 4 `search` | Hash pairs made for one diff function, after one a bucket, largest run first (at least 1; the function can also be the match of other diff functions' pairs); ADR-0017's cap, inert while `hash_min_nodes` is 0 |
| `embedding_model` | `"microsoft/unixcoder-base"` | `pipeline` (builds the embedder, checks its `name`) | The embedding model (E4): a model in `hf_embedder.MODELS`, or `voyage-code-3` for the Voyage API (public targets only, ADR-0005; refused with `alignment_enabled`) |
| `embedding_instruction` | `""` | `pipeline` (hands it to the Hugging Face embedder) | The task instruction put in front of every text embedded, the index's and the checked code's alike, in the model's format (`ModelSpec.instruction_format`; only Qwen3-Embedding has one, `Instruct: {task}\nQuery:`). Empty for none; `v4` sets it. It changes every vector, so the embedder's identity carries its hash and it is not an override a file that `extends` may set ([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), amendment of 2026-12-08). Refused when only whitespace, with `alignment_enabled` and with `voyage-code-3`; the pipeline refuses an embedder handed to it whose identity does not carry it; `toki status` reports it, and `toki check` fails open, for a model with no format |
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
| `judge_backend` | `"api"` | `pipeline` (builds the judge) | How the judge reaches Claude: `api`, the Anthropic API with a key (`ClaudeJudge`), or `cli`, the `claude` CLI on the user's subscription (`ClaudeCliJudge`, D18), clearance in the [architecture reference](./architecture.md#where-code-can-leave-the-machine) |
| `judge_model` | `"claude-sonnet-5-5"` | `pipeline` (builds the judge) | The LLM judge's model (D5); the CLI takes the same full name |
| `prompt_version` | `"p1"` | stage 7 `judge`; `pipeline` (builds the judge) | The judge prompt's version; must equal the judge's own. `p4` (`v2`) is `p1` with a proven pair told its proof; `p5` (`v3`) is `p4` with no language named; `p6` is in no shipped config ([pipeline reference](./diff-check-pipeline.md), Claude judge) |
| `judge_effort` | `"medium"` | `pipeline` (builds the judge) | How hard the judge thinks: `low`, `medium`, `high`, `xhigh` or `max` (`JUDGE_EFFORTS`) |
| `enabled_verdicts` | `[]` | stage 8 delivery rule | Verdicts the delivery rule lets through; only actionable ones (`reuse_existing`, `extract_shared`, `consolidate_cluster`). Empty: report-only, nothing delivered |
| `module_map` | `"fallback"` | `pipeline.check` (reads the map and the modules' public surfaces, or not); stage 8 scope and `public_api` | Where stage 8's module map comes from ([ADR-0012](../decisions/0012-module-map-from-repository-declarations.md)): `fallback`, the first directory under a source root; or `repository`, the target repository's workspace manifests ([derived](./diff-check-pipeline.md#modules-derived-from-workspace-manifests)) and `.toki/modules.toml` ([format](./diff-check-pipeline.md#the-module-map-override-file)), falling back when the override is broken; a module with entry files gets a public surface that `public_api` reads. It changes scope, `public_api` and delivery, so a new value needs a new version |
| `time_budget_s` | `120.0` | `pipeline.check` | Seconds one check may take, adapter setup included, before it fails open (N2, N6); positive |
| `mirror_roots` | `[]` | the families stage (`stages/families.py`) | Groups of path prefixes that mirror each other ([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md)), such as `[["redis", "redis/asyncio"]]`: a shown finding's unit gets as family members the units of its symbol and level at the same relative path under the group's other roots, read at the base (`model.mirror_paths`; roots match whole segments from the top of the path and may nest). Each group needs two or more different, non-empty roots. In no shipped config; an override a repository's file may set |
| `cochange_min_commits` | `2` | the families stage | Non-bulk commits a candidate's line history must share with a shown finding's unit to be a family member (at least 1; B6 of the [build plan](../backlog/abstractions-design.md#build-plan-for-stages-4-and-5-2026-12-13), which stage 4 measures) |
| `cochange_bulk_files` | `30` | the families stage | A commit touching more files than this is bulk (a formatter, a release): it counts for no co-change and makes no hole (at least 1; B6) |
| `cochange_max_candidates` | `20` | the families stage | Co-change candidates whose line histories are read for one unit (not negative; B6) |
| `sweep_copy_nodes` | `20` | the sweep's `group` stage | Named syntax nodes a unit needs to join a copy group (at least 1); step 1's floor ([entry](../../experiments/logs/2026-11-29-sweep-step1.md)) |
| `sweep_top_k` | `10` | the sweep's `group` stage | A near-copy pair is in each other's top `sweep_top_k` among in-scope units of other functions and other copy groups (at block level, also not in a function copied from its own) (at least 1); step 1's |
| `sweep_near_cut` | `0.85` | the sweep's `group` stage | Cosine a near-copy pair must reach (−1 to 1); step 1's; its grey-band sample on hono found 3 of 50 pairs below it worth acting on, under the reading's bar of 5 ([entry](../../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md#metrics)) |
| `sweep_judge_budget` | `300` | `pipeline.sweep` | Judge calls one sweep may make, whole groups only: a group that does not fit is skipped and later ones are tried (not negative; 0 judges nothing); step 1's 150 per layer over two layers (ADR-0015, decision 3) |

The default `exclude_globs` (`DEFAULT_EXCLUDE_GLOBS`): `**/*.test.*`, `**/*.spec.*`,
`**/__tests__/**`, `**/__mocks__/**`, `**/test/**`, `**/tests/**`, `**/fixtures/**`,
`**/*.d.ts`, `**/*.d.mts`, `**/*.d.cts`, `**/node_modules/**`, `**/vendor/**`,
`**/dist/**`, `**/*.generated.*`. `**/` matches any number of directories, none included.
`v1` and `v2` use the same list. `v3` appends Python's: `**/test_*.py`, `**/*_test.py`,
`**/conftest.py`, `**/migrations/**/*.py`, `**/*_pb2.py`, `**/*_pb2_grpc.py`, `**/*.pyi`,
`**/.venv/**/*.py`, `**/venv/**/*.py`, `**/site-packages/**/*.py`, `**/build/**/*.py`.

## Known gaps

- The defaults (and `v0`) are prototype values: `embedding_threshold` 0.0 sends every
  candidate up to `top_k` to the judge; `transform` defaults to `whiten`, which phase 0's
  experiments rejected for Qwen3 (E1); `embedding_model` is UniXcoder. Use `v1`.
- `time_budget_s` has no N2 number yet: `v1`'s 1,800 s is interim, set so that judged
  checks (a median of 89-131 s per case and at most 934 s in phase 0's judged runs, almost
  all sequential judge calls)
  do not fail open in the report-only phase. Phase 1 sets it.
- The `sweep_*` fields are read by the sweep only, never the check. `v1` does not spell them
  out, so it takes their defaults: they came from the sweep's step 1, not from phase 0.
- Several `v1` settings were not tested in phase 0 and keep `v0`'s values; the file's
  comments name them.
- `v4`'s settings other than the instruction and the cut were chosen on plain vectors, and
  its cut rests on one case on hono (backlog, "v4's cut rests on retrieval for the case that
  sets it" and "The sweep's cut under the embedding instruction").
- `embedding_model` runs bf16 on a GPU and fp32 on a CPU under one version (backlog,
  "Embedding dtype and device in `Config`"): build the index and run checks on the same kind
  of machine.
