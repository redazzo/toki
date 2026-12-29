---
kind: reference
status: current
updated: 2026-12-28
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
([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md), decision 3), is a `Config`
field, and a changed value needs a new `version` (N4). The version keys what is tied to one configuration:

- the **vector transform**, fitted once per version on the first index build and reused by
  every later build under that version (refitting would move every vector and threshold);
- the judge's **verdict cache** did too, keyed by the version and the judge's identity; it
  went with the judge
  ([ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md)), and the
  store's `verdicts` table stays, unused;
- the **index**: `check` fails open unless the index was built under its version;
- every **event**, which carries `config_version`, and the **findings document**, which
  names it once for its findings (ADR-0035, decision 2).

`src/toki/configs/v0.toml` holds the prototype defaults, the same values as `Config(version="v0")`
(a test checks they agree; its judge keys are ignored, as every config's are), so the code's
defaults can change without silently changing `v0`. `src/toki/configs/v1.toml` is the phase-1 (report-only) configuration, from phase 0's
experiments. A comment on each setting cites the experiment entry that chose it, or says no
phase-0 experiment tested it; the file owns those citations. A test pins every field it sets.
`src/toki/configs/v2.toml` is `v1` with hash proof on
([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 11): `hash_min_nodes = 30`,
`hash_max_pairs = 3` and `prompt_version = "p4"`, set together, so no version had hash pairs
judged by an untold `p1` (a rule of ADR-0017 that lapsed with the judge: the prompt is a
judge key, ignored since ADR-0027, and hash proof needs no prompt now); its comments cite the experiment entries
that chose them: the pre-registered
[yield and cost run](../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md) chose
the floor of 30 named nodes (the highest that passed its rule) and the cap of 3 (no cap of
3, 5 or 10 cut a right pair; 3 is the 95th percentile of other functions a function of
typeorm's own reaches by run, read as new), and every later shipped config keeps both. A test pins it as `v1`
plus the two hash settings. It needs its own
index. It was every command's default before `v6`.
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
`src/toki/configs/v6.toml` is `v5` without the judge's keys (`JUDGE_KEYS` in
`model/config.py`: `judge_backend`, `judge_model`, `prompt_version`, `judge_effort`,
`enabled_verdicts`, `sweep_judge_budget`, and the delivery rule's `alignment_threshold`),
the configuration of factual findings
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 11). Its
cut stays `v5`'s `embedding_threshold = 0.70`: with no judge every pair over the cut is shown,
so the cut was counted in real copies lost on 296 saved check runs, with no judge call: 0.70
loses none, 0.71 two, 0.75 seven, and the user chose 0.70
([entry](../../experiments/logs/2026-12-14-phase1-v6-cut.md); ADR-0035, decision 10). `time_budget_s`
stays 1,800 s, set to cover judge calls, until judge-free checks are timed on reused indexes
and large diffs too (the [caller trial](../../experiments/logs/2026-12-14-phase1-facts-caller-trial.md#metrics)
timed six with a fresh index: 33 to 107 s). Every command runs
under `v6` when neither `--config` nor the repository's own `.toki/config.toml` names another
(`--config v5` runs one under `v5`), and `toki setup` writes a `.toki/config.toml` that
extends it; where toki is installed with the CPU-only torch, `v6-cpu` (below) stands in its
place for both. A check makes no judge call under any version
and a sweep none either
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 1). A test pins `v6` as `v5` under another version. Its
index is its own, since the version names the index.

`src/toki/configs/v6-cpu.toml` is `v6` for a machine with no GPU
([ADR-0048](../decisions/0048-a-machine-with-no-gpu-runs-a-smaller-model-under-a-config-of-its-own.md)):
`embedding_model` is `Alibaba-NLP/gte-modernbert-base`, there is no `embedding_instruction`
(the model takes none), and `embedding_threshold` is 0.75. On the four rule datasets that cut
leaves 6% fewer pairs than `v6`'s embedding at 0.70 and keeps 255 of its 259 cosine-route
hits ([entry](../../experiments/logs/2026-12-27-phase1-cpu-model-cut.md)); on 24 real changes
of four projects it keeps all 39 labelled copies `v6`'s embedding showed, with 1.17 times its
findings, and 2.6 times on toki's own changes
([entry](../../experiments/logs/2026-12-28-phase1-cpu-model-real-changes.md)). Its first index
of a repository takes about a third to a quarter of `v6`'s time on 4 CPU cores. Every other
key is `v6`'s, not measured again under this model. It is the default, in place of `v6`,
where toki is installed with PyTorch's CPU-only build for Linux (its version ends in
`+cpu`), which the install script takes where it finds no NVIDIA card: for a command that
nothing names a config for, and as what `toki setup` writes. `--config v6` chooses `v6`
there, and `--config v6-cpu` chooses this one anywhere. A test pins it as `v6` but for those
three keys. Every other key is `v6`'s, carried over and not checked under this model: `top_k`,
the floors, `hash_max_pairs`, `drift_threshold`, and the sweep's `sweep_near_cut` and
`sweep_top_k`, which are `Config`'s defaults (a near cut of 0.85, read on Qwen3 vectors only).
Its index is its own.

The eight files are in `src/toki/configs/`, inside the package, so a built wheel holds them
and an installed toki finds them with no checkout.
How to cut a new version is the [configuration guide](../guides/changing-the-configuration.md).

## The TOML file

`toki check`, `toki history`, `toki index` and `toki sweep` take `--config`, a global option
given before the command or after it, with either of:

- **a shipped config's name** (`--config v6`): a value with no directory part and no `.toml`
  ending. An unknown name is a bad config (exit code 2), and the message lists the names
  shipped and how to give a file's path instead (`toki setup --config` and `extends`, which
  take only a name, list the names alone);
- **the path of a TOML file** (`--config ./my.toml`, `--config path/to/v3.toml`): any other
  value.

Without `--config` they use the repository's own config, `.toki/config.toml` at the top of
its working tree, when it has one ([below](#the-repositorys-own-config)), else the shipped
`v6`, or `v6-cpu` where toki is installed with the CPU-only torch (`default_config` in
`cli.py`; ADR-0048, decision 2); `cli._config_of` chooses, and `cli.py` builds the one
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
exclude_globs = ["**/gen/**"]
```

- Lists (`exclude_globs`, `source_roots`) are TOML arrays.
- Enum fields take their value as a string (`representation`, `transform`, `module_map`).
- A float field accepts an integer (`gap_open = 1`); an integer or float field rejects a
  boolean.
- An unknown key, a value of the wrong type, an unknown enum value, a file that is not TOML
  or cannot be read, or a value outside its range (below) is a `ConfigError`, and the
  command exits 2. The message starts with the file's path and names the key and what is
  accepted: an enum's values, the near spelling of an unknown key (`did you mean
  source_roots for sorce_roots?`), or every key when none is near. So is `windows_enabled` or `window_threshold`: statement windows are
  removed ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 1), and a file that still sets
  either key is refused as unknown. A judge key is not refused: it is ignored, with a
  warning ([below](#judge-keys)).

### The repository's own config

A repository keeps its own settings in `.toki/config.toml`, at the top of its working tree
([ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decision 6). It names the
shipped config it builds on with `extends`, and sets keys on top of it. `toki setup` writes
one with `extends` and the `source_roots` it finds, after a yes, and keeps one already there
([pipeline reference](./diff-check-pipeline.md#composition-pipelinepy-and-clipy)):

```toml
extends = "v6"
source_roots = ["lib", "packages"]
time_budget_s = 600
```

With no `version` of its own, it may set only the keys that cannot make a stored index or a
fitted transform wrong (`OVERRIDABLE_KEYS` in `model/config.py`):

| Key | Why it is safe under the shipped version |
|---|---|
| `source_roots` | Read after the build: modules (the fallback map), the order of hash-pair candidates, the sweep's scope |
| `time_budget_s` | Bounds one check's time |

#### Judge keys

Every config may still set the judge's keys (`JUDGE_KEYS`), and every one is ignored, so a
file written for an older config still loads
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 11):
a repository's file or one `--config` names, on top of any shipped config, with or without
a version of its own, or whole without `extends`; and the shipped `v0` to `v5`, which set
them. `config_from_mapping` and `resolve_config` drop them (`without_judge_keys`), so they
are no override and need no version. `files.read_config_file` and `files.read_config` name
the ones the config itself set in `LoadedConfig.ignored` (a file's own, not those of the
shipped config it extends). The command says so once, as a warning naming the config and the
keys (`commands.ignored_keys_warning`; a file's warning asks to delete the lines, a shipped
config's does not): `toki check` among its warnings (in its text, its JSON and `run.json`),
`toki status` and `toki setup` in the config item of their checks (a file's as its problem,
a shipped config's in what was found), every other command on stderr. `files.load_config`, the experiments' reader, drops them
without a word.

Any other key needs a `version` of its own in the file (such as `version = "v2-shop"`), and
the error says so; a version of a shipped config (`v0` to `v6`, `v6-cpu`) is refused there, since
its index and transform would be shared with a different set of values. With its own
version the file may set any key, and gets its own index.

The keys it sets under the shipped version still change what a run reports, so they are its
**overrides**: each one whose value differs from the shipped config's, spelled as
`config_to_mapping` spells it. `toki check` records them as `config_overrides` in `run.json`
and in the findings document, `toki sweep` in its report (after `config_version`; `{}` for
none), and `toki history` counts the runs of one version and one set of overrides together
(`model.overrides_id`, the keys and values as a person writes them, such as
`source_roots = ["src"]`, which names the group; the [pipeline reference](./diff-check-pipeline.md)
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
[ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decision 7); a table with another key, or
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
| `hash_min_nodes` | `0` | stages 2 `prepare` and 4 `search` | Hash proof ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)): named nodes a run of 4 statements needs to be hashed and paired by hash, and a unit under F4's floor kept hash-only for such a run (not negative). `0` turns hash proof off; `v2` sets 30 |
| `hash_max_pairs` | `3` | stage 4 `search` | Hash pairs made for one diff function, after one a bucket, largest run first (at least 1; the function can also be the match of other diff functions' pairs); ADR-0036's cap (decision 8), inert while `hash_min_nodes` is 0 |
| `embedding_model` | `"microsoft/unixcoder-base"` | `pipeline` (builds the embedder, checks its `name`) | The embedding model (E4): a model in `hf_embedder.MODELS`; or the model a hosted API calls it when `embedding_url` is set. A hosted model sends code to the service its config names, which every run names ([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 4; [ADR-0046](../decisions/0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md), decision 1; [below](#hosted-embedders)) and is refused with `alignment_enabled` |
| `embedding_url` | `""` | `pipeline` (builds the hosted embedder) | The address of a hosted embedding API with OpenAI's `/embeddings` request shape, `https://` or `http://` ([below](#hosted-embedders)). Empty embeds locally |
| `embedding_key_env` | `""` | `pipeline` (the hosted embedder reads the key from it) | The environment variable holding the API's bearer key, never the key itself; empty sends no key (a local server). Refused without `embedding_url`; `toki status` reports it unset |
| `embedding_max_tokens` | `0` | `pipeline` (the hosted embedder's limit and identity) | The most tokens one text sent to a hosted model may have, counted as UTF-8 bytes; stage 3 splits longer units. `0` takes the model's context from toki's table of known models, and a model not in it is a problem until this is set ([below](#hosted-embedders); [ADR-0046](../decisions/0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md), decision 3). Part of the embedder's identity. Refused with a local model |
| `embedding_batch_texts` | `0` | `pipeline` (the hosted embedder's requests) | The most texts one request to a hosted model carries; `0` is 128. Not in the identity. Refused with a local model |
| `embedding_batch_tokens` | `0` | `pipeline` (the hosted embedder's requests) | The most tokens one request to a hosted model carries; `0` is 100,000, or the token limit when that is larger. Refused under the token limit, and with a local model. Not in the identity |
| `embedding_instruction` | `""` | `pipeline` (hands it to the Hugging Face embedder) | The task instruction put in front of every text embedded, the index's and the checked code's alike, in the model's format (`ModelSpec.instruction_format`; only Qwen3-Embedding has one, `Instruct: {task}\nQuery:`). Empty for none; `v4` sets it. It changes every vector, so the embedder's identity carries its hash and it is not an override a file that `extends` may set ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 1). Refused when only whitespace, with `alignment_enabled` and with a hosted model; the pipeline refuses an embedder handed to it whose identity does not carry it; `toki status` reports it, and `toki check` fails open, for a model with no format |
| `transform` | `"whiten"` | stage 3 `fit_transform` | Vector post-processing against cosine inflation: `none`, `mean_centre`, `whiten` |
| `whiten_dims` | `256` | stage 3 `fit_transform` | Principal directions whitening keeps (fewer if the fit spans fewer; at least 1). Under `representation = "both"` it applies to each half, so vectors are twice as wide, both halves cut to the smaller half's count |
| `top_k` | `10` | stage 4 `search` | Candidates kept per unit and level (at least 1) |
| `embedding_threshold` | `0.0` | stage 4 `search` | Cosine below which a candidate is dropped: every pair at or above it is a finding (ADR-0035, decision 10) |
| `drift_threshold` | `0.1` | stage 5 `suppress` | Cosine distance past which a suppressed unit has drifted and is reported again (0-2) |
| `alignment_enabled` | `false` | `pipeline` (runs stage 6 or not); stage 8 | With it off, a cosine finding's ranges are both units' whole ranges (ADR-0035, decision 3) |
| `alignment_tau` | `0.5` | stage 6 `align` | Match offset τ: an aligned node pair scores cosine − τ (−1 to 1; E3) |
| `gap_open` | `1.0` | stage 6 `align` | Penalty for the first skipped node of a gap (not negative; E3) |
| `gap_extend` | `0.5` | stage 6 `align` | Penalty for each further skipped node (not negative; E3) |
| `module_map` | `"fallback"` | `pipeline.check` (reads the map and the modules' public surfaces, or not); stage 8 (where each unit sits, `company`'s modules, `existing`'s `importable`) | Where stage 8's module map comes from ([ADR-0038](../decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md)): `fallback`, the first directory under a source root; or `repository`, the target repository's workspace manifests ([derived](./diff-check-pipeline.md#modules-derived-from-workspace-manifests)) and `.toki/modules.toml` ([format](./diff-check-pipeline.md#the-module-map-override-file)), falling back when the override is broken; a module with entry files gets a public surface. It changes each finding's modules, `company`'s modules and `existing`'s `importable`, so a new value needs a new version |
| `time_budget_s` | `120.0` | `pipeline.check` | Seconds one check may take, adapter setup included, before it fails open (N2, N6); positive |
| `sweep_copy_nodes` | `20` | the sweep's `group` stage | Named syntax nodes a unit needs to join a copy group (at least 1); step 1's floor ([entry](../../experiments/logs/2026-11-29-sweep-step1.md)) |
| `sweep_top_k` | `10` | the sweep's `group` stage | A near-copy pair is in each other's top `sweep_top_k` among in-scope units of other functions and other copy groups (at block level, also not in a function copied from its own) (at least 1); step 1's |
| `sweep_near_cut` | `0.85` | the sweep's `group` stage | Cosine a near-copy pair must reach (−1 to 1); step 1's; its grey-band sample on hono found 3 of 50 pairs below it worth acting on, under the reading's bar of 5 ([entry](../../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md#metrics)) |

The default `exclude_globs` (`DEFAULT_EXCLUDE_GLOBS`): `**/*.test.*`, `**/*.spec.*`,
`**/__tests__/**`, `**/__mocks__/**`, `**/test/**`, `**/tests/**`, `**/fixtures/**`,
`**/*.d.ts`, `**/*.d.mts`, `**/*.d.cts`, `**/node_modules/**`, `**/vendor/**`,
`**/dist/**`, `**/*.generated.*`. `**/` matches any number of directories, none included.
`v1` and `v2` use the same list. `v3` appends Python's: `**/test_*.py`, `**/*_test.py`,
`**/conftest.py`, `**/migrations/**/*.py`, `**/*_pb2.py`, `**/*_pb2_grpc.py`, `**/*.pyi`,
`**/.venv/**/*.py`, `**/venv/**/*.py`, `**/site-packages/**/*.py`, `**/build/**/*.py`.

### Hosted embedders

With `embedding_url` set, toki embeds through that service: any API that takes OpenAI's
`/embeddings` request (a model and a list of texts in, a vector per text out, a bearer key),
such as OpenRouter, OpenAI, or a local Ollama or LM Studio server. Every unit of every index
build and check goes there, with the key read from the variable `embedding_key_env` names.
toki names the service as each run starts (below). The three keys change every
vector, so a repository's config sets them under a `version` of its own:

```toml
extends = "v6"
version = "v6-openrouter"
embedding_model = "qwen/qwen3-embedding-8b"
embedding_url = "https://openrouter.ai/api/v1/embeddings"
embedding_key_env = "OPENROUTER_API_KEY"
embedding_instruction = ""  # v6's instruction is for Qwen3 run locally; refused with a hosted model
```

Tokens are counted as UTF-8 bytes, an upper bound, against a token limit: a longer unit is
split before it is sent. The limit is `embedding_max_tokens` when the config sets it, else
the model's context from toki's table of known models (the preferred models below, matched
by the name after the last `/`); a model in neither is a problem that `toki status` names,
and a check fails open saying to set `embedding_max_tokens`, rather than guess
([ADR-0046](../decisions/0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md), decision 3).
Nothing is truncated only while the limit is at most the model's real context, as its
server counts it: set it from the model's card, and lower for a server that runs the model
with a shorter context than the card's (a local server often does). `toki status` shows the
limit and where it came from. Requests carry at most `embedding_batch_texts` texts (128)
and `embedding_batch_tokens` tokens (100,000, or the limit when larger): lower them for a
service whose per-request limits are smaller.

The embedder's identity, which keys the index build, is the address's host, the model and
the limit (`openrouter.ai:qwen/qwen3-embedding-8b/max40960`), so a changed limit builds the
index again; the batch sizes change no vector and are not in it. toki does not notice a
model a service changes under one name. The width of the vectors is the service's.
toki knows no service by name ([ADR-0046](../decisions/0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md)): the address, the model and the key variable all come
from the config, for every service. Up to the tag `v0.11.0`, `embedding_model =
"voyage-code-3"` with no `embedding_url` named Voyage's API; it is now refused as an unknown local model, and a
config for Voyage gives `embedding_url`, `embedding_key_env` and `embedding_max_tokens`
like any other. Alignment and `embedding_instruction` are refused with any hosted model.

An `http://` address sends the key in clear text, so it is refused with `embedding_key_env`
set unless its host is this machine (`localhost`, or a loopback address such as `127.0.0.1`
or `[::1]`); use `https://` for any other host. toki follows no redirect: a service that
answers with one is an error naming where it pointed, so set `embedding_url` to that
address if you trust it. An address with no host or a bad port is a problem that
`toki status` names. The key is read without the whitespace around it, and one holding a
space, a control character or a non-ASCII character is refused, naming the variable but
never printing its value.

**Reporting the service.** See
[ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 4.
`toki status` names the service's host, address and key variable, and `toki check`, `toki
index` and `toki sweep` name them on stderr before they start ("toki check: sending code to
openrouter.ai (https://openrouter.ai/api/v1/embeddings, the key in OPENROUTER_API_KEY), to
embed it"). A branch or a cloned repository's config can name any host, and any environment
variable as the key, and the next run sends the code and that variable's value there: read
an untrusted repository's `.toki/config.toml` before you run toki in it.

**Preferred models.** Models known to be good at code embeddings, as served by OpenRouter
(its model list, 2026-12-19); their contexts are toki's table of known models
(`KNOWN_CONTEXTS` in `adapters/openai_embedder.py`). This is advice: toki accepts any model, and no cut has been
measured for any of these (v6's 0.70 was chosen for Qwen3-Embedding-0.6B, run locally), so expect to
set your own `embedding_threshold`.

| Model (OpenRouter id) | Context | Why |
|---|---|---|
| Codestral Embed (`mistralai/codestral-embed-2505`) | 8,192 | Mistral's embedding model built for code retrieval |
| Qwen3-Embedding-8B (`qwen/qwen3-embedding-8b`) | 40,960 | The large sibling of Qwen3-Embedding-0.6B, which E4 measured locally |
| text-embedding-3-large (`openai/text-embedding-3-large`) | 8,191 | A general text model, as a fallback |

## Known gaps

- The defaults (and `v0`) are prototype values: `embedding_threshold` 0.0 makes every
  candidate up to `top_k` a finding; `transform` defaults to `whiten`, which phase 0's
  experiments rejected for Qwen3 (E1); `embedding_model` is UniXcoder. Use `v6`.
- `time_budget_s` has no N2 number yet: `v1`'s 1,800 s is interim, set so that judged
  checks (a median of 89-131 s per case and at most 934 s in phase 0's judged runs, almost
  all sequential judge calls)
  do not fail open in the report-only phase. A check makes no judge call since ADR-0027;
  six judge-free checks with a fresh index took 33 to 107 s (the caller trial), and reused
  indexes and large diffs are still untimed; phase 1 sets it.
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
