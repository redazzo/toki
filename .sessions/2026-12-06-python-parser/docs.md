# Docs ledger

Every change a durable doc must reflect, logged by the session that made it. Close-out
works through this file; nothing here may be left `open` when the folder is deleted.

Status values: `done` (the doc was changed in that session), `open` (still to do; say who
does it), `none` (checked; no doc needs it, and why).

## Changes

| Session | What changed | Doc that owns it | Status |
|---|---|---|---|
| S1 | New `adapters/tree_sitter_common.py`: `UnitMaker` (units from byte offsets, char and line index, node counts) and node helpers moved out of `ts_parser.py`; TS output byte-identical | `docs/reference/diff-check-pipeline.md` (Adapters table), `docs/reference/architecture.md` (modules table), `CLAUDE.md` (Architecture, Modules: eight modules with no port) | done |
| S1 | Backlog entry "Left by the hash-proof build" named `ts_parser.py` `_named_nodes`/`_node_count`, now in `tree_sitter_common.py` | `docs/backlog.md` | done |
| S1 | Pipeline reference "The TypeScript parser" section | `docs/reference/diff-check-pipeline.md` | none: it names no moved helper and no behaviour changed |
| S2 | New `adapters/py_parser.py` (`PythonParser`: `.py`/`.pyi`; units, sub-blocks, docstrings, tokens, statements, node counts, exports per D2/D3/D10); not wired into `make_parser` yet (S3) | `docs/reference/diff-check-pipeline.md` (Adapters table, new section "The Python parser") | done |
| S2 | `tree_sitter_common.py` now also holds the walk (`TreeWalk`, `Pending`, `Frame`, hooks; sub-block symbol `<fn>.<kind>@<n>`; functions-then-blocks order) and the token loop (`tokens`, `TokenRules`); `named_spans` takes a skip predicate and `uncounted` types; TS output byte-identical | `docs/reference/diff-check-pipeline.md` (Adapters table), `CLAUDE.md` (Architecture, Modules) | done |
| S2 | New dependency `tree-sitter-python`; `tree_sitter_python` added to the import-linter I/O contract | `pyproject.toml` (the contract is the doc) | done |
| S2 | Backlog "Left by the hash-proof build" named the `_tokens` walk, now `tree_sitter_common.tokens`, shared by both parsers | `docs/backlog.md` | done |
| S2 | Docs that say toki parses TypeScript only (F16) | site pages and guides | done (S6: `site/faq.md`, `getting-started.md`, `index.md`, `configuration.md` say TypeScript and Python, and Python repositories use `--config v3`; the guides done in S3) |
| S3 | New `adapters/multi_parser.py` (`MultiParser`, `LANGUAGES`): one `Parser` over TypeScript and Python, each built on first use; `pipeline.make_parser` returns it, so checks, builds and sweeps read Python | `docs/reference/diff-check-pipeline.md` (Adapters table; both parser rows no longer say "not yet served") | done |
| S3 | New `pipeline.source_files(config, paths, parser=None)`: the files a parser supports and `exclude_globs` keeps; `parse_at` uses it | `docs/reference/diff-check-pipeline.md` (status and check warning paragraphs) | done |
| S3 | `toki status`'s `source_roots` item counts the parseable files under the roots (all files when none is named) and reports a problem when none is; `toki check` warns the same (A4) | `docs/reference/diff-check-pipeline.md` (status, check warnings), `docs/reference/configuration.md` (`source_roots` row) | done |
| S3 | `NO_CODE_TO_INDEX` names no language ("no function large enough to index in a file toki parses …") | `docs/guides/running-a-sweep.md` (the quoted message) | done |
| S3 | Guides say TypeScript or Python: check a diff, install, sweep; adding a parser is an entry in `LANGUAGES`, not a factory branch | `docs/guides/checking-a-diff.md`, `installing-toki.md`, `running-a-sweep.md`, `adding-an-adapter.md` | done |
| S3 | Under v2, a Python repository is checked with TypeScript-shaped `exclude_globs` (`.pyi`, `test_*.py`, `conftest.py` not dropped) and the p4 prompt | `configs/v3.toml`, configuration reference | done (S4: v3 carries the Python globs and p5; still not the default, D7 in S6) |
| S3b | `model.module_of`: a source root may have several segments (`src/toki`), matched from the top of the path; of the roots that match, the longest is skipped; a root never matches the file name; single-segment roots as before (hono and every shipped config unchanged) | `docs/reference/diff-check-pipeline.md` (shared helpers, known limitations), `docs/reference/configuration.md` (`source_roots` row) | done |
| S3b | Backlog "Source roots below the top directory" narrowed: multi-segment roots work; what is left is roots matched lower than the top (one root for every nested `src`) and `experiments/common.under_roots` (S5a) | `docs/backlog.md` | done |
| S3b | Backlog "The source-root warning counts every file" was stale after S3 (it counts parseable files now): renamed "The source-root warning tests roots at any depth", keeping only the `under_root`/`module_of` drift | `docs/backlog.md` | done |
| S3b | Status count and check warning (`commands._under`, `under_root`) with a multi-segment root | none: `under_root` already matched roots of several segments, at any depth, so `src/toki` counts the same files `module_of` names modules for | none |
| S3b | This repository's `source_roots = ["src/toki"]` | `.toki/config.toml` | done (S6: setup wrote `["src"]`, edited to `["src/toki"]`) |
| S4 | Judge prompt `p5`: `p4` with "pairs of TypeScript code units" read "pairs of code units", the one change; added to `PROOF_TELLING_PROMPTS` (`p4`, `p5`), so hash proof runs under it; `p1`/`p4` text unchanged (a test pins `p1`'s SHA-256); verdict cache keys on `prompt_version`, so no cached verdict of v1/v2 is touched | `docs/reference/diff-check-pipeline.md` (Claude judge, Prompt and Request), `docs/reference/configuration.md` (`prompt_version`, `hash_min_nodes` rows) | done |
| S4 | New shipped config `v3`: `v2` + 11 Python-only `exclude_globs` (each ends `.py`/`.pyi`, so the TypeScript file set is v2's) + `prompt_version = "p5"`; header says neither was chosen by an experiment, p5 untested on TypeScript, every threshold "carried over from TypeScript, not checked on Python"; not the default (`DEFAULT_CONFIG` stays `v2`) | `docs/reference/configuration.md` (Versions, glob list, shipped versions), `README.md` (shipped configs), `docs/guides/installing-toki.md` | done |
| S4 | The guide's worked example cut `v3` from `v2`; `v3` now exists, so it cuts `v4` from `v3`, and says a value no experiment chose says so | `docs/guides/changing-the-configuration.md` | done |
| S4 | `v3.toml`'s header and `p5`'s comment cite no experiment yet: S5b's entries (thresholds on Python, p4-vs-p5 on hono) must be cited there, or in a new version if v3 has shipped | `src/toki/configs/v3.toml` | done (S5b: header lists both entries; each checked value cites the thresholds entry, `p5`'s comment cites the p4-vs-p5 entry's "differs"; values unchanged) |
| S4 | CLAUDE.md's overview names v1/v2 only and says nothing of Python | `CLAUDE.md` (Project overview) | done (S6: Python, v3 not the default, multi-segment roots, the record) |
| S4 | v3's Python exclude globs cite the glob check logged in S5a (D14) | `src/toki/configs/v3.toml` header | done (S5b: header and the globs' comment cite the thresholds entry: none drops source, two drop only tests, nine match nothing of toki) |
| S5a | New target `TOKI` in `experiments/target.py` (tag `python-experiment-2026-12-07` @ `4249a2a`, local until pushed; the clone is seeded from the local repository) | `experiments/README.md` (Target) | done |
| S5a | `runner.check_target` takes a dataset for any pinned target and returns it (hono when the dataset names none); `runner.main` and `e2_verdicts.captured_on` clone that target | `experiments/README.md` (Runner) | done |
| S5a | `runner.retrieval_config` keeps the config's `prompt_version` under hash proof (`flag-all` would fail `Config`'s check); unchanged otherwise | `experiments/README.md` (Runner, Retrieval only) | done |
| S5a | `common.under_roots` matches roots of several segments from the top, as `module_of` does (never the file name); `partial-v1` regenerates byte-identical | `experiments/README.md` (none needed: it named no rule), `docs/backlog.md` ("Source roots below the top directory": the `under_roots` clause dropped) | done |
| S5a | `partial_clones.py --target toki`: a `Language` (donor kinds, simple-statement kinds, `whole_line`, `not_donor_heads`) and a `Plan` per target; Python donors `for`/`while`/`if` (not `elif`)/`with`; new dataset `partial-toki-v1` (100 cases) | `experiments/README.md` (Datasets) | done |
| S5a | New experiment config `experiments/configs/v3-toki.toml` (v3 + `source_roots = ["src/toki"]`) | `experiments/README.md` (configs paragraph) | done |
| S5a | `threshold_sweep.py`: `--dataset/--config/--run` for one dataset; proven pairs pass every cut and cost a call at every cut; `cosine_hits` per cut; `keeps_all` reads cosine-route hits (E2's sets read as before) | `experiments/README.md` (Phase-1 settings) | done |
| S5a | New script `experiments/python_grammar.py` (grammar comparison and glob check, free) | `experiments/README.md` (new section "Python on toki") | done |
| S5a | Pre-registration of the Python threshold check: Question, Arms, Dataset snapshot, Config, frozen hashes | `experiments/logs/2026-12-07-phase1-python-thresholds.md` | done (Metrics, Decision and the `logs/README.md` row: open, S5b) |
| S5b | `prompt_check.summarise` gives two prompts' `agreement` (on actionable and on verdict: `within`, `cross`, `gap`, `unanimous_flips`); test added | `experiments/README.md` (Judge prompt) | done |
| S5b | `prompt_check`'s default (phase-1) pairs cannot be drawn now: the S18b judged data directories are named by the full config's hash, which fields added to `Config` since have changed; the `--set` form needs no index | `experiments/README.md` (Judge prompt) | done |
| S5b | Pre-registration of the p4-vs-p5 check on the hono pair set (27 pairs, 162 calls; rule: `gap` ≤ 0.05, no unanimous flip, wrong +1 / right −1 at most by majority) | `experiments/logs/2026-12-07-judge-prompt-p5.md` | done (Metrics, Decision and the `logs/README.md` row: open, S5b after the run; precedent adds the row with the result) |
| S5b | The `logs/README.md` rows for both entries | `experiments/logs/README.md` | done (S5b) |
| S5b | Metrics and Decision of the Python threshold check: floors 5 and 3 comparable, `hash_min_nodes` 30 differs (0.25 against 0.44); precision 29/29; 0.65 holds (`keeps_all` 0.75); no glob wrong for toki; hits 17 hash, 12 cosine | `experiments/logs/2026-12-07-phase1-python-thresholds.md` | done |
| S5b | Metrics and Decision of the p4-vs-p5 check: differs (one unanimous flip, `development_wrong-02`); rules 1, 3, 4 hold | `experiments/logs/2026-12-07-judge-prompt-p5.md` | done |
| S5b | v3's status: checked thresholds cite the entry; `hash_min_nodes` and the rest still carried over; p5 "differs" | `docs/reference/configuration.md` (Versions, v3 paragraph) | done |
| S5b | Backlog "Re-check p5 against p4" (trigger: before a p5 config becomes the default) and "Hash proof's node floor on Python" (trigger: another Python repository on v3, or a proven Python pair answered wrong) | `docs/backlog.md` | done |
| S5b | `experiments/configs/v3-toki.toml` keeps its old comments | none: frozen by hash in the committed pre-registration | none |
| S5b | `runner.FlagAllJudge.classify` reads `pair.scores.cosine`, which raises for a proven pair with a hash-only unit; case p014 failed open in the retrieval screen | `docs/backlog.md` | done (S6: backlog "The experiment harness after the Python check"; not fixed, the script is frozen by hash) |

| S6 | `toki setup`'s source folders (`commands._source_folders`) count only files `pipeline.source_files` keeps (parseable, not excluded), so a folder of Markdown is not proposed | `docs/reference/diff-check-pipeline.md` (`toki setup`) | done |
| S6 | This repository set up: `.toki/config.toml` (`extends = "v3"`, `source_roots = ["src/toki"]`), toki section in `CLAUDE.md`; "How to work here" says to run `uv run toki` here (the installed 0.2.0 has no v3) and to leave the section's words to `toki setup` | `.toki/config.toml`, `CLAUDE.md` | done |
| S6 | A Python repository should run `toki setup --config v3` (default stays v2) | `docs/guides/installing-toki.md`, `site/getting-started.md`, `site/faq.md`, `site/configuration.md`, backlog "Re-check p5 against p4" | done |
| S6 | Backlog: Python module map (F10, with F11's flat layouts), reimpl set for Python, harness faults (FlagAllJudge, plant indent), one rule for top-anchored roots (under ##Source roots), F12 note on "Structural features", "Languages other than TypeScript" → "… and Python" (with the language-names line) | `docs/backlog.md` | done |
| S6 | Record of the effort | `docs/records/2026/2026-12-06-python-support.md`, records index | done |
| S6 | Definition of done: no tick earned; section 3 status notes toki's own repository is set up (not merged) | `docs/definition-of-done.md` | done |

## Renames and removals

Old names that docs may still use. Close-out greps `docs/` and CLAUDE.md for each one.

| Session | Old name | New name, or "removed" |
|---|---|---|
| S1 | `ts_parser._named_nodes`, `_FileParse._node_count`, `_make`, `_CharIndex` | `tree_sitter_common.named_spans`, `UnitMaker.node_count`, `UnitMaker.make`, `_CharIndex` |
| S2 | `ts_parser._Pending`, `_Frame`, `_FileParse._visit`/`_block`/`_unit`/`_scope_name`/`_container_exported`, `_tokens`, `_template` | `tree_sitter_common.Pending`, `Frame`, `TreeWalk._visit`, hooks `block`/`function_statements`/`scope_name`/`container_exported`, `tokens`, `_template` |
| S6 | `commands._source_folders(root, excluded)` | `_source_folders(root, config)` (through `pipeline.source_files`) |
| S3 | `commands._no_source_root(config, files: Callable)` (files read lazily, skipped with no roots) | `_source_warnings(config, files: Sequence)`, files always read; the rule shared with `toki status` as `_source_problem` |

## For close-out

- **Record:** S1 — the TypeScript parser's generic half moved to `adapters/tree_sitter_common.py`; hono v4.13.19's 4316 units from 458 files dumped before and after, byte-identical.
- **Record:** S2 — `PythonParser` on the shared base (walk, sub-block symbols and token loop now shared); hono dump still byte-identical; on toki's own `src/`, `tests/`, `experiments/` (162 files) it gives 2698 function units and 2461 sub-blocks. Node counts leave out Python `block` nodes and string quotes so they stay comparable with TypeScript's; S5a's grammar comparison checks the floors.
- **Record:** S3 — `MultiParser` serves both languages, grammars loaded on first parse (status stays light); toki's own HEAD: 52 of the 57 files under `src` parseable, `toki status` ready.
- **Record:** S3b — `module_of` takes source roots of several segments, the longest leading match skipped; a repository that names a multi-segment root (for the sweep's scope, say `packages/api`) now gets different check modules: its files are named by the folder below that root instead of the top directory. This repository sets `source_roots = ["src/toki"]` (S6), so `adapters/`, `stages/`, `model/` … are modules.
- **Backlog:** S3 review — `toki setup`'s source folders (`commands._source_folders`) filter HEAD files with `path_excluded` alone, not `pipeline.source_files`, so setup can propose a `source_roots` folder holding no parseable file, which status then flags. Trigger: S6 runs `toki setup` here, or the next change to setup.
- **Backlog:** S3 review — the "toki reads TypeScript and Python files" text (`commands._none_parseable`, `pipeline.NO_CODE_TO_INDEX`) and `multi_parser.LANGUAGES`' suffixes (kept in step with each parser's `supports` by a test) name the languages outside one table. Trigger: a third language.
- **Record:** S4 — shipped `v3` (v2 + Python-only exclude globs + prompt `p5`, p4 with no language named); not the default; neither change chosen by an experiment, p5 unchecked against p4 until S5b. `p1`'s text pinned by SHA-256; no v1/v2 verdict cache entry changes (the cache keys on version and `prompt_version`).
- **Record:** S5a — toki pinned as an experiment target (local tag `python-experiment-2026-12-07`, to be pushed with the branch); `partial-toki-v1`, 100 planted Python cases (all 100 checked to apply, parse and land inside their host); the Python threshold check pre-registered with rules for the floors (share within 0.10 of hono's), precision (≥ 0.80), the cut (0.65 holds if it keeps every cosine-route hit) and the globs; no model call in S5a.
- **Backlog:** S5a — `partial_clones.plant` takes the indent of the host's insertion line, so TypeScript hosts whose first statement ends on a deeper-indented line get planted code at that indent (harmless for TypeScript; Python hosts avoid it by `whole_line`). Trigger: a new partial set for TypeScript.
- **Backlog:** S5a review — `experiments/common.under_roots` repeats `module_of`'s top-anchored root match (`model/units.py`); a small pure helper in `model/` both call would make one rule. Not done in S5a, whose pre-registration freezes the measured `src/toki` files. Trigger: the next change to `module_of` or `under_roots`.
- **Record:** S5b — both checks run as pre-registered: on toki's Python, floors 5/3 comparable, node floor 30 differs, precision 29/29, 0.65 holds but only on cosine-route hits at 0.995+ (17 of 29 hits by hash proof, 16 of them under 0.65); p5 vs p4 "differs" on one unanimous flip; v3 unchanged in values, its comments cite both entries; the default-config question (D7) goes to the user.
- **ADR candidates:** D8 (S6) — Python support and a new default config; recommendation: no ADR.
