# Sweeping a repository

`toki check` only catches duplication introduced by a new diff. To surface pre-existing
duplication across your codebase, use `toki sweep`: it runs an all-pairs comparison across
every function and block in a commit (comparing functions to functions and blocks to blocks)
and clusters copies and near copies into groups.

Sweeps are strictly report-only. You—or a coding agent—inspect the groups and decide what to
consolidate. Run a sweep when you first adopt toki, and periodically afterward to clear
accumulated duplication. Unlike `toki check`, it isn't part of your commit loop.

## 1. Define the scope

A function or block is included if it lives under your config's `source_roots` (`["src"]` by default) at
any depth and passes the standard noise filter: at least 5 statements for functions and 3 for
blocks, excluding tests, type declarations, generated code, and vendored files. `toki setup`
populates `source_roots` in `.toki/config.toml`, and `toki status` shows how many files it
covers.

To exclude additional paths like examples or benchmarks, set `exclude_globs`. Because this
replaces the default exclusion list and changes what gets indexed, your config must declare
its own `version` ([Configuration](configuration.md#customizing-anything-else)).

## 2. Declare intentional duplication

Some duplication is deliberate—like a deprecated module kept alongside its replacement, or
isolated packages that can't share dependencies. Declare these in `.toki/sweep.toml` at the
commit you're sweeping so they don't clutter every report:

```toml
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]
reason = "the core adapters are removed in v5; their packages succeed them"
```

Any pair whose two files match two different globs in the same entry is excluded, and the
report logs how many pairs each rule filtered out. On hono, this single rule removed 25 of 91
groups.

## 3. Run the sweep

```bash
toki sweep --rev main --out ~/reports/sweep.json
```

`--rev` defaults to `HEAD`. A sweep reads only that commit, so uncommitted work is not in
it: commit it first, or run `toki check` on it. If the commit isn't indexed yet,
`toki sweep` makes the index first (or reuses an existing index from `toki check`). Including index creation, a full sweep
took 34 seconds on hono (single GPU) and 49–127 seconds on redis-py.

While the report doesn't quote source code, it does list file paths and function names. For
private repos, always write it outside any repository.

## 4. Read the summary

Without `--json`, `toki sweep` prints a readable summary. Here's an excerpt from sweeping
toki itself at commit `30ec579`, before its Voyage adapter became the one for any
OpenAI-compatible API:

```text
toki sweep: 13 groups of copies to look at in 30ec57992f93
  under config v6, cosines from Qwen/Qwen3-Embedding-0.6B

g-near_copies-d75abe53105ad19a  2 functions (near copies), best cosine 0.968
  src/toki/adapters/py_parser.py:239-270 _statements
  src/toki/adapters/ts_parser.py:393-441 _statements

g-near_copies-ff8d60f226a1e306  2 functions (near copies), best cosine 0.954
  src/toki/adapters/hf_embedder.py:299-310 HuggingFaceEmbedder.embed
  src/toki/adapters/voyage_embedder.py:124-139 VoyageEmbedder.embed
```

Each group includes an ID, size, kind, and member list. There are two kinds:

- **Copy groups (`copies` in the JSON report)**: Functions or blocks with identical
  normalized code. In a 100-group audit by a
  panel of LLM agents, 100% of copy groups were accurate.
- **Near-copy groups (`near_copies` in the JSON report)**: Mutual nearest neighbors in embedding space with a
  cosine of at least `0.85`. Treat these as leads—roughly half of sampled near-copy groups
  were accurate.

The excerpt above shows why inspection matters: the two `_statements` functions implement the
same traversal across two language parsers, while the two `embed` methods belong to separate
embedding backends. Only reading the code tells you which—if either—should be consolidated.

## 5. Triage each group

Groups are sorted by size and cosine, **not** by importance: copy groups first (largest to
smallest), then near-copy groups (highest to lowest max cosine). Because the ranking doesn't
know about drift, high-value targets can sit deep in the list—on redis-py, three of the four
clones that maintainers later fixed or consolidated appeared at rank 250 or below. Don't stop
at the top.

For each group, apply the same two checks as a diff finding
([Reading findings](findings.md#the-rules)): are they functionally equivalent,
and has one drifted from the other (`git log -L`)? A coding agent acts on its
own judgement here too, so tell it first if you want to approve each refactor.

For large reports, start with the JSON report's `roll_up` (written with `--out FILE` or
`--json`; the text summary has no roll-up):
- `findings` merges nested groups within the same file (a function and its inner blocks
  usually represent one issue).
- `places` highlights files containing multiple consolidated findings where a single refactor
  can clean up several at once.

Common false positives to watch for: a function paired with a nested function inside it, a
caller paired with its callee, inverse operations (`encode`/`decode`, `save`/`load`), and
shared structural boilerplate.

## Sweep limitations

- **No hash proof.** Sweeps catch whole functions and blocks with identical normalized code, but short
  copied runs inside otherwise different functions are only caught by `toki check`.
- **Doesn't fail open.** Config errors (like a malformed `.toki/sweep.toml`) abort the sweep
  with a fix message and write no report.
- **Read-only.** Sweeps don't modify code or record answers.

See [Run a sweep](https://github.com/redazzo/toki/blob/main/docs/guides/running-a-sweep.md)
for the full guide, and
[the sweep report](https://github.com/redazzo/toki/blob/main/docs/reference/diff-check-pipeline.md#the-sweep-report)
for the JSON schema.
