# Judge prompt p7 against p6: marking the new unit's changed lines

Does `p7` name a fix that reached one copy, and stop reading that fix as a difference of job,
without naming one-sided changes that are not there? `p7` is `p6` with the new unit's changed
lines marked and one rule about them (Arms). It is in no config. The Question, the Arms, the
Dataset snapshot and the Config were committed on branch `feat/judge-prompt-p7`, with `p7`,
before any call under `p7`; Metrics and Decision are added after the run.

## Question

In the [family rule trial](./2026-12-13-abstractions-family-rule-trial.md), E2's fix to
redis-py's `parse_client_list` (split on the first `=`) left `parse_client_info` without it.
toki searched the pair (cosine 0.71), and `p6` judged it `not_similar` because one splits on
the first `=`: the line the fix added. The judge is not told which lines changed. `p7` marks
them, and says that a difference only on marked lines is a change that reached one copy, not a
difference of job, to be named in `proposed_change` under every verdict (the backlog's [Real
consolidations toki misses](../../docs/backlog.md#real-consolidations-toki-misses)).

**Recall set** (one-sided fixes in checks, where the new unit is `modified`):

- **R1**, redis-py E2: the pair `parse_client_list` ~ `parse_client_info`.
- **R2**, hono `38f756dd`: the pairs between the units that got `sanitizeHeaderValue` (V1,
  ALB) and V2, which did not.
- **R3**, TanStack Query `ed20b6d75`: react's `useBaseQuery` fix ~ preact's `useBaseQuery`.

A recall item is **caught** when the finding for its pair is shown (stage 8 keeps it) and its
`proposed_change` names the fix and the unit that lacks it. For R2, caught means at least one
shown pair names V2's missing `sanitizeHeaderValue`.

**Precision set** (copies where no change reached one side only):

- **K1**, redis-py `a4b71929`: `Sentinel.discover_master`, sync and async, the same edit
  made to both.
- **K2**, redis-py `510586d3`: `Pipeline._execute_pipeline`, sync and async, the same edit
  made to both.
- **M**, the replay's deliberate mirrors: every check finding in the
  [p6 replay](./2026-12-12-judge-prompt-p6-trial-replay.md)'s `p6` arm whose new unit is
  `modified` and whose two units have the same file name and symbol in two parallel package
  or directory trees (`redis/` and `redis/asyncio/`, `react-query` and `preact-query`, and so
  on). The list is drawn by that rule from the replay archive's `p6` outputs, and written to
  the run folder (`mirrors.json`) before the first `p7` call. Sweeps are left out: nothing is
  marked in a sweep, whose units have no change.

A **false lack** is a `proposed_change` that says one unit lacks a change on the new unit's
marked lines when the other has it, or when it follows from what the new unit alone is for. A
**false flip** is a pair `p6` answers `not_similar` or `intentional` and `p7` answers
`reuse_existing` or `extract_shared` on the strength of the marked lines (its reasoning cites
them), where the pair is not a copy worth sharing by this repository's rule for a finding.
Each claim is read against the code in the clone.

**Noise.** Each arm judges R1 to R3, K1 and K2 three times (fresh caches each time) and M once.
An item counts by the majority of its three runs.

**Rule.** `p7` passes when all three hold:

1. it catches at least 2 of R1 to R3, R1 included (`p6` caught R2 and R3 in the replay and
   missed R1 in the trial);
2. it catches every recall item that `p6` catches in this run;
3. over K1, K2 and M, it makes at most 1 false lack and at most 1 false flip more than `p6`.

A pass leads to a config naming `p7` (a new version, with its own decision); a fail leaves
`p7` in no config and the reasons in the backlog.

**Control.** The replay's third known one-sided fix, redis-py's RESP2 buffer guard
(`5f4ded82`), is a sweep group. In a sweep `p7`'s request is `p6`'s byte for byte, so it is
not run.

**What it cannot show.** `p7`'s rule was written with E2 in view, so R1 is development data;
R2 and R3 were known to the prompt's author too. The cases are few, and the reader of the
claims is the session that wrote `p7`.

## Arms

| Arm | Prompt | System text SHA-256 |
|---|---|---|
| `p6` | `system_prompt("p6")` | `7509d50f32bf48acf271df61aac77a75e650a28fef196652eef7d34a96668ee2` |
| `p7` | `system_prompt("p7")` | `e3fc8c11e96a9ef637a54b65f5773df9d03e54783fbba97823c6d4e6d7858811` |

`p7` differs from `p6` in its system text in three places (`_p7` in
`src/toki/adapters/claude_judge.py`, which a test checks): the format paragraph says that a
changed line of the new unit is shown as `<line> + | <code>` and that an added unit has no
marks; a paragraph after step 1 gives the rule above; `proposed_change` names a change on
marked lines under every verdict, `not_similar` included. In the request, `p7` marks each line
`marked_lines` gives (a `modified` unit's changed lines); the match unit is never marked. Its
verdict cache keys on the marked lines too, so the same code with other lines changed is
asked afresh. A proven pair is told its proof under both arms. Both use the `cli` judge,
`claude-sonnet-5-5` at `medium` effort (v5's).

## Dataset snapshot

Public repositories only (ADR-0014):

| Item | Repository | Check |
|---|---|---|
| R1 | redis/redis-py | fix `7339c87e` applied uncommitted at its parent `68483c13`, as in the family rule trial |
| K1 | redis/redis-py | fix `a4b71929` applied uncommitted at its parent `0fe06b2e`, as in the family rule trial |
| K2 | redis/redis-py | fix `510586d3` applied uncommitted at its parent `32457732`, as in the family rule trial |
| R2 | honojs/hono | `--commits e3bf8c89..38f756dd`, as the replay ran it |
| R3 | TanStack/query | `--commits 3f107055..ed20b6d7`, as the replay ran it |
| M | the replay's four projects | each check of the replay whose `p6` output holds a mirror, with the replay's `--commits` |

## Config

Eight files in [`runs/2026-12-13-judge-prompt-p7/configs/`](./runs/2026-12-13-judge-prompt-p7/configs/),
`<project>-<arm>.toml`, one per project and arm. Each is the config its case ran under before,
with `prompt_version` set to the arm's and `version = "p7pre-<project>-<arm>"`: redis-py's is
[the family rule trial's](./runs/2026-12-13-abstractions-family-rule-trial/s2-config-redis-py.toml)
(`extends = "v5"`, `source_roots = ["redis"]`); hono's, TanStack Query's (`query`) and toki's
are the p6 replay's (`extends = "v4"`, in its archive's `replay/configs/`) without
`sweep_judge_budget`, since nothing here sweeps. Every one resolves to hash proof on
(`hash_min_nodes = 30`) and the `cli` judge, `claude-sonnet-5-5` at `medium`. Each run of an
item, the three repeats included, uses a toki home of its own, so no run reuses another's
verdicts. Each run output's `config` block goes in the run folder beside it.
