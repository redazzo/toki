# Judge prompt p3: verbatim copies and boilerplate are not `intentional`

Does a prompt that asks `intentional` for a design reason the code or its place shows, and
calls short boilerplate `not_similar`, turn more real copies actionable without flagging more
wrong pairs? Written on 2026-12-02 on branch `test/judge-prompt-p3`, on top of `b1130c6`,
before any judge call. Under
[ADR-0014](../../docs/decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)
(decisions 4 and 5), this entry gives the private repository's set and results as counts,
metrics, its commit and SHA-256 hashes only: it quotes no code, names nothing from that
repository, and holds no prompt, answer or example from it.

## Question

Backlog, "Verbatim copies judged `intentional`" (High): the sweep's trigger is met. On hono,
`p1` calls verbatim copies of specific logic `intentional` because the two units sit in
"parallel, self-contained modules"
([step 2](./2026-11-30-sweep-step2-hono.md),
[step 1](./2026-11-29-sweep-step1.md#metrics)); on the private repository, most of the
copies it calls `intentional` are short guards that differ only in literals, which `p1`'s own
`not_similar` line covers. `p2` fixed the first and lost precision
([its entry](./2026-11-24-judge-prompt-p2.md#decision)). Everything in this section was
written before the first judge call.

**The prompt.** `p3` (`adapters/claude_judge.py`) differs from `p1` in three places: the
`intentional` line (a design reason the code shown or the units' file paths make visible: a
platform, runtime or data-representation adapter, a separately published package or a
deprecated copy beside its replacement, a comment naming a deliberate fork; parallel,
self-contained modules alone are not one; a verbatim or consistently renamed copy of
substantial logic is not `intentional` without such a reason), the `not_similar` line (short,
idiomatic code that differs only in messages, literals or names is `not_similar`, not
`intentional`), and the "when in doubt" rule (what a copy is, as in `p2`; doubt resolves to
`not_similar`, never to `intentional`). Everything before the verdict list and from
"Confidence:" on, the range rules among it, is `p1`'s word for word (a unit test checks it).
It was drafted from the sets' development part only, and from S0's reading of `p1`'s
reasonings on the copy groups that went into that part; no held-out pair's code or label was
read while drafting. It is not revised after any verdict.

**Sets.** The labelled sweep pair set built by `experiments/prompt_set.py`
(`experiments/README.md`, "Judge prompt"), one per repository, frozen below. Kinds: `right`,
a copy labelled worth acting on by hand; `wrong`, a pair of any layer labelled not worth
acting on; `near`, a near-copy worth acting on (development only). The held-out part
decides; the development part is reported and does not decide.

**Rule (D4).** `p2`'s form, on the held-out part: `p3` passes if more `held_out_right` pairs
are actionable (`reuse_existing` or `extract_shared`) than under `p1`, and no more
`held_out_wrong` pairs are. Two readings, by actionable calls and by pairs with a majority of
the 3 calls actionable; it passes only if both agree that it does. The two repositories are
two runs, and the rule reads them together: `right` counts are summed over both runs, and the
`wrong` count must not rise in either run (so a precision loss on one repository is not
offset by a gain on the other, N1). Each run's own `passes` in `summary.json` is reported
beside it. Verbatim and renamed copies are reported apart (`by_form`) and do not decide.

**Cost (D5).** 3 fresh calls per pair and prompt, `p1` and `p3` interleaved. A cap of 400
attempts per run, counting every failed attempt; each repository is its own run. Hono: 27
pairs, 162 calls; the private repository: 45 pairs, 270 calls. A failed call is asked again
within the cap; a failure that names a usage or rate limit stops the run, and running it
again resumes from `calls.json`.

## Arms

`p1` and `p3`, each judging the same pairs of each set, through
`experiments/prompt_check.py --set FILE --prompts p1,p3` (both parts). Nothing else differs.
The code is frozen at these SHA-256 hashes; they are checked by hand before the first call,
and the run does not start if any differs:

| File | SHA-256 |
|---|---|
| `experiments/prompt_check.py` | `c934c8c8ad1f6045a3100d10bfdf1005f136cb68def1549c2c7022014a0d34e8` |
| `experiments/prompt_set.py` (`unit_from`, imported at run time) | `808627a3db186c0ffb99f25a3214f40223660392d77dbaa990367538cd884af1` |
| `src/yotadiff/adapters/claude_judge.py` (both prompts) | `dee4512035e0ad5ebd1fbf6176886674ffbc5b299c151bb4c12ae87b10722144` |
| `src/yotadiff/adapters/claude_cli_judge.py` | `1657f502ddb485e30876880316fc9e242527f17287a9cf3e7d64bb580748f367` |
| `src/yotadiff/adapters/claude_cli.py` | `14a9b91cdc15eba9e6555b78e8bf4800e3f63e6efd52938e1776dacae1011e08` |
| `config/v1.toml` (unchanged) | `6707fab0ed0998da83b1d7239d89be15fc9f5b915b11edc789484ac379d7478b` |
| `p1`, `system_prompt("p1")` (unchanged) | `c91195d0a55a4e08a1ba9eb065a904e7b4f0fde8759322d2b7b4c3a4473607ad` |
| `p3`, `system_prompt("p3")` | `1b36dc77695dca274debdceeb936949625f3bf76efefe5ea210428e97dbdf28e` |

## Dataset snapshot

Both sets were built with seed `20261121` (`common.SEED`). Pairs whose reasoning S0 read (the
`intentional` copy groups of each step 2 report) are development only; the held-out part
takes every other `right` pair and 10 `wrong` ones by the seeded round robin over layers.

- **Hono** `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`), build
  `47c4d76148df482c939390faffe1f4b6`:
  [`runs/2026-12-02-judge-prompt-p3/hono-set.json`](./runs/2026-12-02-judge-prompt-p3/hono-set.json),
  SHA-256 `7ffded0f25e6a12a9fb2d81fda95ea0962c4f758d897891a18739d6b6c0a6fd5`, 27 pairs, from
  the step 1 run and rerun's hand reads and the step 2 cached report (their hashes are in the
  set's `inputs`). Held out 15: right 5 (verbatim 4, renamed 1), wrong 10 (copies 3, all
  deprecated-adapter copies; near-copies 4; grey band 3). Development 12: right 6 (verbatim 3,
  renamed 3), wrong 3, near 3.
- **The private repository** at `4144465b0d45f76a9359ce6750fef06cafc05bff`, build
  `eefba3c5237846ffa38f59882d9b8f17`: `judge-prompt-p3/set.json` in its data directory's
  `experiments/`, SHA-256 `98b3c63a2d3ee0c2f5551781ab4b6b95fa7012c8937e240168c9d4c8d8e0148c`,
  45 pairs, from step 1's hand reads, the step 2 report and a blind hand read of one pair per
  `intentional` copy group (D2). Held out 23: right 13 (verbatim 5, renamed 8), wrong 10
  (copies 1, near-copies 5, grey band 4). Development 22: right 3, wrong 16 (copies 12,
  near-copies 1, grey band 3), near 3. The user's audit of 4 of the hand-read groups touches
  the development part only.

## Config

`config/v1.toml` with `prompt_version` replaced: `claude-sonnet-5-5`, effort `medium`, the
pipeline's verdict set, ranges asked for, the CLI judge (`claude` 2.1.333 when written). One
`claude` process per call, no internal retry. Output (`pairs.json`, `calls.json`,
`summary.json`): hono in [runs/2026-12-02-judge-prompt-p3/](./runs/2026-12-02-judge-prompt-p3/);
the private repository in `judge-prompt-p3/` in its data directory's `experiments/`
(`prompt_check` refuses a path inside this repository for it).

## Metrics

Run on 2026-12-02, after the frozen hashes above were checked and all matched. Hono: 162
attempts, 0 failed; the private repository: 270 attempts, 0 failed (each under its cap of
400). Each run's `summary.json` holds the set's SHA-256 as frozen above.

Actionable (`reuse_existing` or `extract_shared`): calls (of 3 per pair) and pairs with a
majority of the 3 calls actionable. Every actionable call had ranges inside both units, so
stage 7's range check drops none. "Split" is pairs whose 3 verdicts were not all the same, in
parentheses those that split on actionable or not.

**Hono**

| Stratum | Pairs | p1 calls | p3 calls | p1 pairs | p3 pairs | Split p1 | Split p3 |
|---|---|---|---|---|---|---|---|
| held-out right | 5 | 15/15 | 15/15 | 5 | 5 | 0 (0) | 0 (0) |
| — verbatim | 4 | 12/12 | 12/12 | 4 | 4 | | |
| — renamed | 1 | 3/3 | 3/3 | 1 | 1 | | |
| held-out wrong | 10 | 7/30 | 4/30 | 2 | 1 | 1 (1) | 3 (3) |
| development right | 6 | 2/18 | 1/18 | 0 | 0 | 2 (2) | 1 (1) |
| — verbatim | 3 | 2/9 | 1/9 | 0 | 0 | | |
| — renamed | 3 | 0/9 | 0/9 | 0 | 0 | | |
| development wrong | 3 | 4/9 | 2/9 | 1 | 1 | 2 (1) | 1 (1) |
| development near | 3 | 6/9 | 5/9 | 2 | 2 | 1 (0) | 1 (1) |

**The private repository** (counts only)

| Stratum | Pairs | p1 calls | p3 calls | p1 pairs | p3 pairs | Split p1 | Split p3 |
|---|---|---|---|---|---|---|---|
| held-out right | 13 | 38/39 | 37/39 | 13 | 13 | 1 (1) | 2 (2) |
| — verbatim | 5 | 15/15 | 14/15 | 5 | 5 | | |
| — renamed | 8 | 23/24 | 23/24 | 8 | 8 | | |
| held-out wrong | 10 | 2/30 | 0/30 | 1 | 0 | 2 (1) | 0 (0) |
| development right | 3 | 0/9 | 0/9 | 0 | 0 | 0 (0) | 0 (0) |
| development wrong | 16 | 0/48 | 0/48 | 0 | 0 | 2 (0) | 0 (0) |
| development near | 3 | 8/9 | 6/9 | 3 | 2 | 1 (1) | 0 (0) |

**The rule, both runs read together.** Held-out right, summed: calls 53/54 under `p1`, 52/54
under `p3`; pairs by majority 18 and 18. Held-out wrong: hono 7 to 4 calls and 2 to 1 pairs;
the private repository 2 to 0 calls and 1 to 0 pairs. Each run's own `passes` is false on
both readings.

- `p1` already makes every held-out copy actionable by majority (hono 5 of 5, the private
  repository 13 of 13), so the held-out part leaves `p3` no room to gain on `right`. The
  copies `p1` calls `intentional` are the ones that went to development (their reasoning
  had been read; see the Dataset snapshot).
- On those development copies `p3` does not make them actionable either: hono 2 to 1 calls
  of 18, the private repository 0 to 0 of 9. Its calls move from `intentional` to
  `not_similar` (hono 16 `intentional` of 18 under `p1`, 0 under `p3`, 17 `not_similar`; the
  private repository 9 `intentional` to 9 `not_similar`).
- Every actionable held-out wrong call on hono is on the 3 deprecated-adapter copies
  (verbatim): 7 of 9 calls under `p1`, 4 of 9 under `p3`, which calls them `intentional` in
  the other 5 (2 under `p1`), as its text names deprecated copies beside their replacement.
- `p3` gives no `intentional` verdict at all on the private repository (0 of 135 calls,
  against 45 of 135 under `p1`): every non-actionable call there is `not_similar`.
- `intentional` calls carrying ranges, all strata: hono 25 under `p1`, 6 under `p3`; the
  private repository 27 and 0.

## Decision

**`p3` fails.** The rule asks for more held-out `right` pairs actionable, summed over both
runs, and no more held-out `wrong` pairs in either run. The second holds (hono 7 to 4 calls
and 2 to 1 pairs, the private repository 2 to 0 and 1 to 0), the first does not: 53 to 52
calls and 18 to 18 pairs. Both readings fail. `p3` stays in `claude_judge.py` beside `p1` and
`p2`, in no config; `p1` and `config/v1.toml` are unchanged.

The held-out part could not show the gain the backlog entry asks for: `p1` was at the
ceiling on it, since every copy whose `intentional` verdict started the work had its
reasoning read and went to development. On those development copies `p3` does not turn them
actionable; it moves them from `intentional` to `not_similar`, so on the report it shifts
them out of the `intentional` section rather than into the delivered groups. What `p3` does
show is a cleaner label set: fewer actionable wrong pairs on both repositories and no
boilerplate filed as `intentional` on the private one. These readings came
after the verdicts and do not change the outcome. A next attempt needs held-out copies that
`p1` misses and that no one has read the reasoning for, for example from a fresh sweep run.

## Note after the run (2026-12-02)

After the Decision, the private-output guards of `prompt_check.py`, `prompt_set.py`,
`sweep_judge.py` and `sweep.py` moved into two helpers, `sweep.private_root` (`--repo`, and
ADR-0014 accepted for a script that sends code) and `sweep.private_out` (outside this
repository and the target), and `prompt_check.py` gained `--repo` so that it also refuses
output inside the target repository (ADR-0014, decision 4); before, it checked only this
repository. `prompt_set.py`, which sends no code, no longer needs ADR-0014 accepted. This run's private outputs were outside both. The SHA-256s in Arms are
those of the files that ran; the committed `prompt_check.py` and `prompt_set.py` differ from
them only in that guard, which no judged pair passes through.
