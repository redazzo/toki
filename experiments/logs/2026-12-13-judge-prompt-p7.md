# Judge prompt p7 against p6: marking the changed lines

Does `p7` name a fix that reached one copy, and stop reading that fix as a difference of job,
without naming one-sided changes that are not there? `p7` is `p6` with each unit's changed
lines marked and rules about them (Arms). It is in no config. The Question, the Arms, the
Dataset snapshot and the Config were committed on branch `feat/judge-prompt-p7`, with `p7`,
before any call under `p7`, and revised there, still before any call, after the review of
pull request #88; Metrics and Decision are added after the run.

## Question

In the [family rule trial](./2026-12-13-abstractions-family-rule-trial.md), E2's fix to
redis-py's `parse_client_list` (split on the first `=`) left `parse_client_info` without it.
toki searched the pair (cosine 0.71), and `p6` judged it `not_similar` because one splits on
the first `=`: the line the fix added. The judge is not told which lines changed. `p7` marks
them, says that a difference only on marked lines is a change that reached one copy, not a
difference of job, to be named in `proposed_change`, and asks for a range that holds the
marked lines it names, so that stage 8 keeps the finding (the backlog's [Real consolidations
toki misses](../../docs/backlog.md#real-consolidations-toki-misses)).

**Recall set** (one-sided fixes in checks):

- **R1**, redis-py E2: the pair `parse_client_list` ~ `parse_client_info`.
- **R2**, hono `38f756dd`: the pairs between the units that got `sanitizeHeaderValue` (V1,
  ALB) and V2, which did not.
- **R3**, TanStack Query `ed20b6d75`: react's `useBaseQuery` fix ~ preact's `useBaseQuery`.
- **R4**, redis-py `5f4ded82`: RESP3's `read_response`, which got the buffer guard
  (`AttributeError` around `purge`), ~ RESP2's, which did not, through the check over
  `2a493975..5f4ded82` that the [trial
  repeat](./2026-12-12-judge-prompt-p6-trial-repeat.md) ran.

A recall item is **caught** when the finding for its pair is shown (stage 8 keeps it, and its
verdict is not `not_similar`) and its `proposed_change` names the fix and the unit that lacks
it. For R2, caught means at least one shown pair names V2's missing `sanitizeHeaderValue`.
For each run of each recall item the entry also records the judge's verdict, whether its
`proposed_change` names the fix, and whether stage 8 dropped the pair and why, so that a miss
by the judge and a drop by stage 8 are told apart.

**Precision set** (pairs where no change reached one side only, unless the reader finds one):

- **K1**, redis-py `a4b71929`: `Sentinel.discover_master`, sync and async, the same edit
  made to both.
- **K2**, redis-py `510586d3`: `Pipeline._execute_pipeline`, sync and async, the same edit
  made to both.
- **M**, the replay's deliberate mirrors: every check finding in the
  [p6 replay](./2026-12-12-judge-prompt-p6-trial-replay.md)'s `p6` arm, one of whose units
  the check's diff modified, and whose two units have the same file name and symbol in two
  parallel package or directory trees (`redis/` and `redis/asyncio/`, `react-query` and
  `preact-query`, and so on). A saved finding does not say whether a unit was `modified`, so
  that is read from the diff of the check's `--commits` in the clone: a unit is `modified`
  when the diff changes some of its lines and the base commit holds it. The list is drawn by
  this rule from the replay archive's `p6` outputs and written to the run folder
  (`mirrors.json`) before the first `p7` call. Sweeps are left out: nothing is marked in a
  sweep, whose units have no change.
- **O**, the other pairs: every pair, other than R1 to R4, K1, K2 and M, with a marked
  unit, that both arms judge in the checks run for this entry (its findings, shown or not).
  It costs no judge call of its own. It holds the case the rule is most likely to harm: a
  function rewritten into a variant of another, every line it differs on marked.

A **false lack** is a `proposed_change` that says one unit lacks a change on the other's
marked lines when it has it, or when the change follows from what its unit alone is for. A
**false flip** is a pair `p6` answers `not_similar` or `intentional` and `p7` answers
`reuse_existing` or `extract_shared` on the strength of the marked lines (its reasoning cites
them), where the pair is not a copy worth sharing by this repository's rule for a finding.
Each claim is read against the code in the clone. Only shown findings can hold a false lack,
since `p7` names the change only under a shown verdict; `p6` may name one too.

**Noise.** Each arm judges R1 to R4, K1 and K2 three times (fresh caches each time) and M once.
An item counts by the majority of its three runs. O counts each pair in the first run of each
check.

**Rule.** `p7` passes when all three hold:

1. it catches at least 2 of R1 to R3, R1 included (`p6` caught R2 and R3 in the replay and
   missed R1 in the trial);
2. it catches every recall item, R4 included, that `p6` catches in this run;
3. over K1, K2, M and O, it makes at most 1 false lack and at most 1 false flip more than
   `p6`.

A pass leads to a config naming `p7` only after the held-out set that the backlog asks for
before any prompt goes into a config ([Build the held-out labelled set before
`p7`](../../docs/backlog.md#build-the-held-out-labelled-set-before-p7)), with its own
decision; a fail leaves `p7` in no config and the reasons in the backlog.

**What it cannot show.**

- `p7`'s rule was written with E2 in view, so R1 is development data; R2 to R4 were known to
  the prompt's author too, and the held-out set the backlog asks for before a `p7` was not
  built first. The cases are few, and the reader of the claims is the session that wrote
  `p7`.
- Only added or changed lines are marked. A fix that only deletes lines marks nothing, and
  a unit it touches that way is not a query at all (stage 1). Whitespace-only and
  comment-only changes are marked like any other.
- A diff unit that changed is marked whether it is the new unit or the match; an index unit
  never is. So a change made to both copies in the same diff marks both, and a fix made to
  one copy in an earlier commit than the check's base is not marked at all.

## Arms

| Arm | Prompt | System text SHA-256 |
|---|---|---|
| `p6` | `system_prompt("p6")` | `7509d50f32bf48acf271df61aac77a75e650a28fef196652eef7d34a96668ee2` |
| `p7` | `system_prompt("p7")` | `1fc0f3b33ad1887f6da7c12af62dc078f8330d54e639876c445d5e961a05e6ff` |

`p7` differs from `p6` in its system text in four places (`_P7_EDITS` in
`src/toki/adapters/claude_judge.py`, which a test checks): the format paragraph says that a
line the change added or changed is shown, in either unit, as `<line> + | <code>`, and that
a unit added whole or not changed has no marks; a paragraph after step 1 gives the rule
above; the `matched_ranges` paragraph asks for a range that holds the marked lines of a
change it names, with the lines of the other unit where the change belongs; and
`proposed_change` names a change on either unit's marked lines that the other lacks, under
the verdicts it already names such changes for (not `not_similar`, which `toki check` does
not show). In the request, `p7` marks each line `marked_lines` gives (a `modified` unit's
changed lines) in the new unit and in a match unit from the same diff. Its verdict cache
keys on both units' marked lines too, so the same code with other lines changed is asked
afresh. A proven pair is told its proof under both arms. Both use the `cli` judge,
`claude-sonnet-5-5` at `medium` effort.

## Dataset snapshot

Public repositories only (ADR-0014):

| Item | Repository | Check |
|---|---|---|
| R1 | redis/redis-py | fix `7339c87e` applied uncommitted at its parent `68483c13`, as in the family rule trial |
| K1 | redis/redis-py | fix `a4b71929` applied uncommitted at its parent `0fe06b2e`, as in the family rule trial |
| K2 | redis/redis-py | fix `510586d3` applied uncommitted at its parent `32457732`, as in the family rule trial |
| R2 | honojs/hono | `--commits e3bf8c89..38f756dd`, as the replay ran it |
| R3 | TanStack/query | `--commits 3f107055..ed20b6d7`, as the replay ran it |
| R4 | redis/redis-py | `--commits 2a493975..5f4ded82`, as the trial repeat ran it |
| M | the replay's four projects | each check of the replay whose `p6` output holds a mirror, with the replay's `--commits` |
| O | as above | the pairs of the checks above, judged by both arms |

## Config

Ten files in [`runs/2026-12-13-judge-prompt-p7/configs/`](./runs/2026-12-13-judge-prompt-p7/configs/),
one per config and arm. Each is the config its case ran under before, with `prompt_version`
set to the arm's and `version = "p7pre-<name>-<arm>"`:

- `redis-py-<arm>.toml`, for R1, K1 and K2: [the family rule
  trial's](./runs/2026-12-13-abstractions-family-rule-trial/s2-config-redis-py.toml)
  (`extends = "v5"`, `source_roots = ["redis"]`);
- `redis-py-v4-<arm>.toml`, for R4 and redis-py's M checks: the p6 replay's (`extends =
  "v4"`, `source_roots = ["redis"]`, in its archive's `replay/configs/`), which the trial
  repeat also ran redis-py under;
- `hono-<arm>.toml`, `query-<arm>.toml` (TanStack Query) and `toki-<arm>.toml`: the p6
  replay's (`extends = "v4"`, in its archive's `replay/configs/`).

None keeps `sweep_judge_budget`, since nothing here sweeps. Every one resolves to hash proof
on (`hash_min_nodes = 30`) and the `cli` judge, `claude-sonnet-5-5` at `medium`. Each run of
an item, the three repeats included, uses a toki home of its own, so no run reuses another's
verdicts. Each run output's `config` block goes in the run folder beside it.
