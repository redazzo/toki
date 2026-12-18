# Sweeping a repository

A check attributes to a change only the copies that the change makes. The copies already in a
codebase need a different tool: `toki sweep` compares every function and block in one commit
with every other unit of its kind, and lists the copies and near-copies it finds, in groups.
The sweep is report-only. Nothing judges the groups: you, or a coding session, read each one in
the repository and decide which to merge.

Run a sweep when you adopt toki in a repository, and again whenever you want to clear old
duplication. It is not part of a coding session's routine; the check is.

## 1. Decide the scope

A unit is in scope when it lies under one of the configuration's `source_roots` folders, at
any depth (`src` by default), and passes the same size floors as a check: at least five
statements for a function and three for a block, with tests, type declarations, generated and
vendored code excluded. `toki setup` writes the source folders it finds into
`.toki/config.toml`, and `toki status` reports how many of the repository's files lie under
them.

To leave out further code, such as examples or benchmarks, set `exclude_globs`. The list
replaces the shipped one rather than adding to it, and it changes what is indexed, so the
configuration needs a `version` of its own
([Configuration](configuration.md#changing-anything-else)).

## 2. Declare the deliberate copies

Some code is kept in two places on purpose: a deprecated module beside its successor, or a
package that must not depend on another. Unless it is declared, the sweep reports it every
time. Declare it in `.toki/sweep.toml`, committed at the commit you sweep:

```toml
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]
reason = "the core adapters are removed in v5; their packages succeed them"
```

A pair whose two files match two different globs of one entry is left out, and the report
counts what each entry left out. On hono, this single entry removed 25 of 91 groups.

## 3. Run the sweep

```bash
toki sweep --rev main --out ~/reports/sweep.json
```

`--rev` defaults to `HEAD`. If the commit has no index yet, the sweep builds one first and says
so; an index that a check built for the same commit is reused. A sweep took 34 seconds on hono
(on one GPU) and 49 to 127 seconds on redis-py, index build included.

The report names files and functions, although it quotes no code. For a non-public
repository, write it outside every repository.

## 4. Read the summary

Without `--json`, the sweep prints a summary. This is the start of a sweep of toki's own
code:

```text
toki sweep: 13 groups of copies to look at in 30ec57992f93
  under config v6, cosines from Qwen/Qwen3-Embedding-0.6B

g-near_copies-d75abe53105ad19a  2 functions (near_copies), best cosine 0.968
  src/toki/adapters/py_parser.py:239-270 _statements
  src/toki/adapters/ts_parser.py:393-441 _statements

g-near_copies-ff8d60f226a1e306  2 functions (near_copies), best cosine 0.954
  src/toki/adapters/hf_embedder.py:299-310 HuggingFaceEmbedder.embed
  src/toki/adapters/voyage_embedder.py:124-139 VoyageEmbedder.embed
```

Each group has an id, its size and kind, and its members. There are two kinds of group:

- **Copy groups** (`copies`): units whose normalised code is identical. Every copy group in a
  sample of 100 groups, judged by a panel of agents, was right.
- **Near-copy groups** (`near_copies`): units whose vectors lie close together, at a cosine of
  at least 0.85. These are leads: about half of the sampled near-copy groups were right.

The groups above illustrate the second point. The two `_statements` functions are one walk
written once per language parser, and the two `embed` methods belong to different embedders;
whether either pair should share code is a decision that only a reading of both sides can
make.

## 5. Decide each group

The report is ranked by size and cosine, not by importance: copy groups first, the largest
first, then near-copy groups by their best cosine. The groups worth acting on are those whose
copies have drifted, and the order does not reflect drift. On redis-py, three of the four
listed copies that the maintainers later merged or fixed came 250 or more groups down. Do not
stop at the top.

For each group, read the members in the repository and answer the same two questions as for a
finding ([Reading findings](findings.md#deciding-what-to-do)): do they do the same job, and
has one ever changed without the other (`git log -L` on each)? Change nothing without the
approval of the person who owns the code.

When the list is long, start from the report's `roll_up`. Its `findings` merge the groups whose
code nests within one file (a whole function and the blocks inside it are likely to be one
problem), and its `places` name the files that hold several of those merged findings, where one
refactor may settle them all.

Two kinds of wrong group recur: a function paired with a function nested inside it, and a
caller paired with its callee. Opposite operations (encode and decode, save and load) and
shared skeletons also appear.

## What the sweep does not do

- **It does not use hash proof.** It finds whole units with identical normalised code, but a
  short stretch copied into two otherwise different functions is found only by a check.
- **It does not fail open.** A setup error, such as a malformed `.toki/sweep.toml`, stops the
  sweep with a message that names the fix, and no report is written.
- **It writes nothing back.** It changes no code and records no answer.

The full guide is
[Run a sweep](https://github.com/redazzo/toki/blob/main/docs/guides/running-a-sweep.md); every
field of the report is in
[the sweep report](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md#the-sweep-report).
