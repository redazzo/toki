# Findings

Source of truth for why each task exists. Verify a cited line before editing it; code moves.
Gathered 2026-12-06 by three read-only agents in S0; line numbers are as of commit 8086278.

## Parser and factory

**F1 — Only one parser, always TypeScript (high).** `make_parser()` (`src/toki/pipeline.py:914-918`)
returns `TypeScriptParser()`; called at `:1154`, `:1247`. Routing is by `supports(path)` only
(`stages/map_units.py:27-31`, `pipeline.py:397` builds, `:531` `exports_of`). A Python file is
silently skipped. Fix: a composite parser that dispatches to the first `supports` match
(adapters/), plus `tree-sitter-python` in `pyproject.toml:18-19` and the import-contract entry
(`pyproject.toml:122`). `docs/guides/adding-an-adapter.md:51-58` already describes this.

**F2 — The Parser contract (reference, high).** `ports/parser.py:10-30`: `supports`, `parse`
(function units first, then sub-blocks with `Level.BLOCK` and `parent`; tolerate syntax
errors; else `AdapterError`), `exports` → `FileExports` (`model/modules.py:169-179`). `Unit`
(`model/units.py:103-128`): dotted `symbol` (`Cls.meth`, blocks `<fn>.<kind>@<n>`), 1-based
inclusive `lines`, `code` from the unit node, `tokens` (`Token` `:38-46`, char offsets, in
order, LITERAL with `literal_type`), `statements` (`StatementNode` `:49-62`, ordered,
non-overlapping, `nodes` = named nodes inside excluding comments, required), `exported`,
`parent`.

**F3 — About half of ts_parser.py is language-generic (medium).** `adapters/ts_parser.py`
(686 lines): walk/`_make`/node count/char & line index, `_Pending`/`_Frame`, `_text`/`_name`,
token loop, `_named_nodes`, `_header`, `_CharIndex` (`:115-166`, `:304-376`, `:528-588`,
`:649-683`) ≈ 330 lines are shareable. TS-only: node-type tables `:41-85`, unit/scope/export
rules `:192-256`, blocks `:260-270`, privacy/decorators `:385-400`, exports `:403-525`,
templates/keyword heuristic/statements `:565-598`. Python from scratch ≈ 450-550 lines; on a
shared base ≈ 250-300, and TS shrinks ≈ 300.

**F4 — Python parser rules to define (high).** Units: `function_definition`,
`decorated_definition` (start at decorator), maybe lambdas bound to names. Scope:
`class_definition`. Blocks: `for`/`while`/`if`/`elif`/`else`/`try`/`except`/`finally`/`with`/
`match`-`case`. Statements: bodies are `block`, headers end at `:`. Literals: `string` (with
f-string interpolation, like TS templates), `integer`, `float`, `true`/`false`/`none`.
Exports: see D2. Also, from the PR #56 review: docstrings are string statements inside the
body and would count toward `min_statements`, statement runs and `hash_min_nodes` unless
skipped like TS doc comments (D10); `decorated_definition` also wraps classes;
`for`/`while`/`try` have `else` clauses; stub bodies (`...`, `@overload`) are units in Python
where TS drops bodiless signatures (the statement floor likely drops them).

## Outside the parser

**F5 — Judge prompt says "TypeScript" (high).** `adapters/claude_judge.py:57`, `:112`, `:178`
("You review pairs of TypeScript code units"). Changing it needs a new `prompt_version` (p5),
which changes `verdict_cache_version` (`model/config.py:194-202`); prompt hashes are pinned in
the hash-proof record (lines 73-75). Check whether `claude_cli_judge.py` shares the text.

**F6 — One `exclude_globs` list, TS-shaped (high).** `model/config.py:44-60`, copied in
`configs/v1.toml:24-27`, `v2.toml:24-39`. Already covers `tests/**`, `test/**`. Python needs
`**/test_*.py`, `**/*_test.py`, `**/conftest.py`, `**/migrations/**`, `**/*_pb2*.py`, `**/*.pyi`,
`**/.venv/**`, `**/venv/**`, `**/__pycache__/**`, `**/site-packages/**`, `**/build/**`. The
directory globs also match `.ts` files (TypeScript ORM migrations, for one), so v3 writes them
Python-only (`**/migrations/**/*.py`), keeping the TS file set of v2 (D4).
`PROOF_TELLING_PROMPTS` (`model/config.py:87`) holds only `p4`: a config with hash proof on and
another prompt fails validation (`config.py:167`), and the judge tells the proof only for
those prompts (`claude_judge.py:314`).
Builds are keyed by `config.version` (`model/records.py:174-186`), not a digest: changing a
value under the same version silently reuses old indexes (N4) — any change needs a new
version. A repo's `.toki/config.toml` may only override `OVERRIDABLE_KEYS`
(`config.py:246`) unless it sets its own `version`.

**F7 — `toki status` says ready with nothing parseable (high).** `_source_roots_item`
(`commands.py:919-931`) counts every file under the roots; no `supports` check. Same for
`_no_source_root` (`commands.py:324`, the check warning at `:223`). Today `toki status` in
this repo says `ready` and a check would end `not checked`. Fix: count parseable files with
`make_parser().supports` plus the exclude test. `pipeline.py:905` notes other CLI paths
never load tree-sitter: the composite should build its parsers lazily so `toki status` stays
light.

**F8 — "no TypeScript function" message (low).** `pipeline.py:120-126` `NO_CODE_TO_INDEX`,
used by `cli.py:674-679`, `:859-861`; quoted in `docs/guides/running-a-sweep.md:148`.

**F9 — F14 modules put all of toki in one module (high, for self-use).** `module_of`
(`model/units.py:276-285`) uses `source_roots=("src",)` and only `parts[0]`; every file in
`src/toki/...` lands in module `toki`, so every pair is `same_module` (affects scope and
`public_api`, `merge_emit.py:124-138`, `search.py:362`). A root like `src/toki` does not work
there. It also blocks the S5a generator: `partial_clones.pick`
(`experiments/partial_clones.py:113-134`) pairs donors and hosts in different modules only, so
it would give no cases on toki. Decided (D5): `module_of` takes a root of several segments,
longest match skipped; single-segment roots unchanged. With it: tests in `tests/test_model.py`;
`docs/reference/diff-check-pipeline.md:73`, `:1721`; `docs/reference/configuration.md:174`;
the backlog entry "Source roots below the top directory" (`docs/backlog.md:781`) narrows to
roots matched at any depth. Watch: `toki setup` writes `source_roots = ["src"]` here, so S6
edits it to `src/toki`; `experiments/common.under_roots` tests only the first segment; a
repository naming a multi-segment root for the sweep gets different check modules (say so in
the record).

**F10 — Module map is TS-only (medium).** `model/modules.py:241-275` (`_SOURCE_SUFFIXES`,
`_EMITTED`, `index.ts`), `adapters/module_map.py` (package.json, tsconfig). Default
`module_map = fallback` never reads it; on Python it finds no manifest and falls back safely.
Python module map → backlog.

**F11 — Setup's folder detection (low).** `commands.py:941` `SOURCE_FOLDERS`,
`_source_folders` `:1057-1064` count any file, not parseable ones; flat Python layouts
(`pkgname/`) are missed. `src/` fits this repo.

**F12 — `embed.structure` is brace-based (low).** `stages/embed.py:211-244`; tests only, no
caller in src. Leave; note in backlog.

## Thresholds

**F13 — Grammar-dependent thresholds never set on Python (high).** `min_statements=5`,
`min_block_statements=3` (v0 values, never tested; `v2.toml:15-18`), `hash_min_nodes=30`
(ADR-0017 d3; named-node count), `RUN_LENGTH=4` (`model/units.py:66`), `sweep_copy_nodes=20`,
`sweep_near_cut=0.85` (Config defaults only). Embedding-side: `embedding_threshold=0.65`
(D44/S18b, in-sample on TS, 0.018 margin), Qwen3-0.6B (E4), `top_k=10`.

## Experiments

**F14 — Experiment tooling is hono/TS-bound (high).** `experiments/runner.py:506` refuses any
target but hono; `common.load_target_units` defaults to HONO (`common.py:83`);
`experiments/target.py:30-32` pins hono. Generators are TS-specific: `partial_clones.py:46-48`,
`reimplement.py:80-134` prompts, `fragments.py`, `fragment_edits.py`, `fragment_cases.py`,
`fragment_harvest.py`; `experiments/sweep.py:337` `SOURCE_EXT`. Reusable: `runner.py` scoring,
`threshold_sweep.py`, `judge_check.py`, `hash_proof.py`, `common.py`, `llm.py`.
`tests/test_fragment_cases.py` freezes SHA-256 manifests: a shared-helper change must keep TS
datasets identical.

**F15 — Smallest credible experiment (medium).** Target: toki's own `src/toki` (public, pinned
in `target.py`). Dataset: a partial-v1-style planted set (port `partial_clones.py` to Python
node kinds), 30 cases, `--seed 20261121`. Steps: retrieval-only screen (free), one judged run
(≈30-40 judge calls a case, ≈1.5 h on the CLI backend, no API spend), `threshold_sweep` on
cached verdicts. Rule stated before the run: precision ≥ 80% (D10, N1), highest 0.05 cut
keeping every hit. Log rules: `experiments/README.md:1015-1035`, pre-registration commit as in
the hash-proof record. Clearance: toki is public (ADR-0014 d3; ADR-0007/0020). Estimate
500-750 hand-written lines: more than one session. Pinning toki needs a pushed tag
or branch: `target.py` clones with `git clone --depth 1 --branch <tag>`.

**F18 — p5 is untested on TypeScript (high).** If v3 becomes the default, TS repositories are
judged with p5. p2–p4 were each tested; a production setting must trace to an experiment.
`experiments/prompt_check.py` may fit a small p4-vs-p5 run on hono pairs (not yet checked).

## Docs

**F16 — Docs that say TypeScript only (medium).** `site/getting-started.md:19`, `site/faq.md:5`,
`site/index.md:33-34,110`, `site/findings.md:10-11`; `docs/guides/installing-toki.md:37`,
`checking-a-diff.md:9,28`, `running-a-sweep.md:9,148`; `docs/reference/configuration.md:203`;
`docs/reference/diff-check-pipeline.md:116,130-134,143,193,1099,1254-1260,1442-1488,1736`;
`docs/backlog.md:1140` ("Languages other than TypeScript").

## Tests

**F17 — Test templates (reference).** `tests/test_ts_parser.py` (384 lines, one test per rule,
helpers `_parse`, `_functions`, real-git `map_units` test `:302`). `tests/fakes/parser.py`
`FakeParser` takes `.ts`/`.tsx` only and `tests/test_ports.py:52` asserts `not supports("x.py")`:
leave both alone.
