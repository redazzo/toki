# v5's build and migrations globs on four Python repositories

Do v5's narrower build and migrations globs keep the real source that v4's `**/build/**/*.py`
and `**/migrations/**/*.py` drop, without keeping build output or numbered migrations? A free
check (no model, no embedder) on four public repositories (ADR-0014). On branch
`feat/v5-narrower-python-globs`, on top of `e6a9634`. The Question, Arms, Dataset snapshot and
Config, with the hashes of the script and the code it runs, were written before the run, but
committed with its Metrics and Decision, in one commit: the run is deterministic and makes no
call, so nothing in it could be steered by the order.

## Question

v3 added 11 Python globs, and its glob check found 9 of them matched no file of toki, so were
unchecked ([Py](./2026-12-07-phase1-python-thresholds.md)). Two drop real source: under `v4`,
pypa/build's `src/build/` (a package named `build`) has 0 of its files parseable (the
[redis-py trial](../../docs/records/2026/2026-12-09-redis-py-trial/README.md)), and
`**/migrations/**/*.py` drops a framework's own migration code (`django/db/migrations/`).
v5 replaces the two:

| v4 | v5 |
|---|---|
| `**/migrations/**/*.py` | `**/migrations/0*.py`, `**/migrations/versions/**/*.py` |
| `**/build/**/*.py` | `**/build/lib/**/*.py`, `**/build/lib.*/**/*.py`, `**/build/bdist.*/**/*.py` |

toki's globs have no character classes (`model/paths.py`: `[` matches itself), so Django's
numbered migrations (`0001_initial.py`, padded to four digits) are matched by `0*.py`. Each
v5 glob matches only paths its v4 glob matches, so v5 keeps every file v4 keeps
(`tests/test_cli.py` checks it on sample paths); what this entry measures is what v5 keeps
that v4 dropped.

**Rules**, stated before the run:

- **(1) Source kept.** On each target, every file under its source root that v4's two globs
  drop and that is code the package runs (not a test, a numbered migration or build output) is
  kept by v5. A file that v5 still drops is **wrong**.
- **(2) Output still dropped.** On each target, every file v5 newly keeps (one of v4's two
  globs matches it, none of v5's does) is either code the package runs or an empty package
  `__init__.py`. A numbered migration or a build output v5 keeps is a **lost exclusion**.
- **(3) pypa/build.** v5 leaves pypa/build's `src/` with as many parseable files as `v2`
  leaves it (11 at the trial's reading).

v5 is adopted when all three hold. A wrong file or a lost exclusion is raised with the user
before v5 ships. A glob that matches no file of any target is reported as not checked.

## Arms

Two configs, `v4` and `v5` (below), each with `source_roots` set to the target's package
directory; one run of `experiments/v5_globs.py` reads both:

```bash
uv run python -m experiments.v5_globs experiments/logs/runs/2026-12-10-phase1-v5-globs/globs.json
```

## Dataset snapshot

Public targets, each at a pinned tag (`experiments/target.py`), shallow-cloned into the
git-ignored `.cache/targets/`:

| Target | Tag | Commit | Source root |
|---|---|---|---|
| toki | `python-experiment-2026-12-07` | `4249a2aeedba739f7cfa3b2c7c1bdb7515c94334` | `src/toki` |
| pypa/build | `1.6.1` | `89cccef40df9011f03bec18cf52c53d1096ed6ee` | `src` |
| redis-py | `v8.2.0` | `84a89958a55c64c538a24f7eb412eaea117c40cf` | `redis` |
| django | `6.1.4` | `839abf0081a919cce3b73c11830df1a3482f2443` | `django` |

## Config

| File | SHA-256 |
|---|---|
| `src/toki/configs/v4.toml` | `0df2690a7f714087bdc71f14c9197b35765f2cbb7a1b891e957ffa3d7c402e31` |
| `src/toki/configs/v5.toml` | `a48ae2c6327f4a55ed02dc8ca6ffc5e053ac50562144f012b28b9514c9e6e125` |
| `experiments/v5_globs.py` | `3fa7dd19b7726db4deec38e34b20d44be2ecc90110338d059b192e2cf9f194a1` |
| `experiments/python_grammar.py` (`glob_check`) | `f2f1f33619123c798931984ff031d30da503dbbb7e7d843c07f89b06639b4a29` |
| `src/toki/model/paths.py` (`glob_matches`) | `be732eb90c21b7fc2e867e27baa21f674d28ad4a41f5d77f48a530fa0c0c65aa` |

After the run, the entry was renamed from `2026-12-10-v5-globs.md` to take the `phase1-`
prefix (the [naming rule](../README.md)), which changed the name in two files' comments and
nothing else: `v5.toml` is now
`6d0e8fcda3de2e530e93bfe80a36af9d6c031d6ad1b81ad4fe6b765db6a91d92` and `v5_globs.py`
`40f0d76d07431d580deb256cc678e780f106fe8f64fb8774f93bcfd5e655a7bb`. A second run with the
renamed files wrote a byte-identical output.

## Metrics

Run on 2026-12-10 in 6 s; output
[runs/2026-12-10-phase1-v5-globs/globs.json](./runs/2026-12-10-phase1-v5-globs/globs.json) (SHA-256
`43a37f64196ed345d6ea8b1af9ec8e409ecf057286a841223db994001d51ba0f`). Files under each source
root that toki parses and the config keeps:

| Target | Files at the commit | Under the root | Parseable, `v4` | Parseable, `v5` |
|---|---|---|---|---|
| toki | 1864 | 59 | 53 | 53 |
| pypa/build | 101 | 14 | 0 | 13 |
| redis-py | 458 | 122 | 121 | 121 |
| django | 7089 | 3689 | 852 | 878 |

What the changed globs match (all files of the target; under the root in brackets):

| Target | Glob | Matches |
|---|---|---|
| pypa/build | `**/build/**/*.py` (v4) | 13 (13): all of `src/build/`, the package |
| django | `**/migrations/**/*.py` (v4) | 316 (49) |
| django | `**/migrations/0*.py` (v5) | 63 (23): numbered migrations of `django/contrib/*/` and the test apps |
| toki, redis-py | any of the seven | none |

Every file v5 keeps that v4 dropped (read with `pipeline.source_files` under v5 and
`path_excluded` under v4, all files of each target):

- **pypa/build**, 13: `src/build/`'s modules (`__init__.py`, `__main__.py`, `_builder.py`,
  `env.py`, `util.py` and eight more), one of them the empty `_compat/__init__.py`. `v2`, which
  has no Python globs, also counts 13 under `src` at this commit.
- **django**, 26: the 19 modules of `django/db/migrations/` (`autodetector.py`, `executor.py`,
  `loader.py`, `operations/models.py`, …; its `__init__.py` is 96 characters) and the empty
  `__init__.py` of 7 `django/contrib/*/migrations/` folders.
- **toki, redis-py**: none.

`**/migrations/versions/**/*.py`, `**/build/lib/**/*.py`, `**/build/lib.*/**/*.py` and
`**/build/bdist.*/**/*.py` match no file of any target. Build output is not committed, and no
target uses Alembic.

## Decision

**Each rule, as written before the run:**

- **(1) Source kept: holds.** No file under a source root that v4's two globs drop and that
  the package runs is dropped by v5: pypa/build's 13 and django's 19 `db/migrations` modules
  are kept.
- **(2) Output still dropped: holds.** Of the 39 files v5 newly keeps, 31 are code the
  package runs and 8 are empty package `__init__.py` files; every numbered migration of
  django is still dropped.
- **(3) pypa/build: holds.** 13 parseable files under `src`, as under `v2` at this commit (the
  trial's 11 was an earlier commit's count).

**v5 is adopted** as v4 with the two globs replaced. Not checked by this look: Alembic's
`versions/` and setuptools' build folders, which no target commits; each was written from the
tools' documented layouts.
