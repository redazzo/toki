# The family rule trial: does the calling session extract where the maintainers did?

A field check of the caller, the coding session that reads `toki check`'s findings under its
instruction section ([ADR-0026](../../docs/decisions/0026-the-caller-finds-families-in-the-findings.md)).
Six headless sessions, one per case, each reviewed a real fix from hono or redis-py at the fix's
parent, with a trial instruction text that allows more extraction than `main`'s. Their decisions
are scored against what the maintainers later did: the copies they consolidated, and the copies
they keep on purpose. The question, the trial text, the cases and the scoring were fixed in
the working folder before any run (2026-12-13, approved by the user); this entry was written
after the runs, the same day, on branch `docs/family-rule-trial`. It sets no rule and decides
no setting.

## Question

With an instruction text that lets the caller extract where one shared function would be
simpler for every caller, does it (a) take the extraction where one is right, including the
shared smaller part of a pair, and (b) find a family's abstraction with all its members, while
still keeping the copies that should stay apart?

**The judge is the maintainers' history**, not Claude: a consolidation they made after the
reviewed fix is a case to extract (and their code shows the shared helper was usable); copies
they keep side by side and edit in step are a case to keep. Each run is scored:

- did toki show a finding on the copies? If not, it is toki's miss, and the caller is not
  scored on that run;
- the caller's decision against the maintainers': extract or reuse where they extracted, keep
  where they kept;
- for a family, the members it named against the members they merged;
- its proposal against theirs: the same helper, a simpler one, or a different one.

**No rule.** Six cases, one run each, one arm: the counts are leads, not a pass or fail.

**What it cannot show.** There is no arm under `main`'s text, so a decision the trial text
allowed and `main`'s would also allow is not the trial text's doing. E4's consolidation
(2026-04) is older than the model's training cutoff, so the model may have seen its helper. The
cases were chosen and scored by the session that ran them.

## Arms

One arm, in two parts.

- **S2, toki's findings.** Each session runs `toki check` itself, as its instruction section
  says, and decides what it shows. Six cases: E1–E4, K1, K2.
- **S2b, planted findings.** toki showed no finding on the copies in E1–E3 (Metrics), so those
  three were run again with one finding on the copies planted into `toki check`'s output: verdict
  `extract_shared`, confidence medium, no proposed change, and a factual reasoning written by
  Claude (E2's replaced the judge's `not_similar` on the same pair). A wrapper printed the
  planted text, rendered by toki's own renderer, for `toki check`, and passed every other command
  to the real toki. The planted texts are in the run folder (`planted-<case>-check.txt`).

The trial text is `main`'s instruction section (`src/toki/instructions.md` at `733bb2a`) with
its pair and family rules changed (the user's D2): extract or reuse when the copies implement
one rule and one shared function would be simpler for every caller, not only when forgetting
one copy would make the program wrong; the shared smaller part of a pair or a family may be
proposed; importability and file:line evidence still required; keep stays the default for
boilerplate and for copies that do one job in different ways. The whole text is
[`trial-text.md`](./runs/2026-12-13-abstractions-family-rule-trial/trial-text.md) in the run
folder; `diff src/toki/instructions.md` against it shows every change.

## Dataset snapshot

All public (ADR-0014). Each case is a fix applied uncommitted at its parent, in a clone holding
only `main` at that parent plus one local commit adding the trial text as `CLAUDE.md`'s toki
section and the repository's `.toki/config.toml`: no remote, tags, reflog or later branch, so
no commit newer than the parent was reachable.

| Case | Repository | Reviewed fix (parent) | The copies | The maintainers later |
|---|---|---|---|---|
| E1 | hono | `66daa2ed` (`fa2c74fe`), 2026-04-15, validate JSX attribute names; adds one guard to both copies by hand | `src/jsx/base.ts` `JSXNode.toStringToBuffer`'s props loop; `src/jsx/jsx-runtime.ts` `jsxAttr` | `6cbe361b` (#5512, 2026-11-05): `attributeToBuffer` in `base.ts`, called by both; names drift (`jsxAttr` lacked boolean handling) |
| E2 | redis-py | `7339c87e` (`68483c13`), 2025-10-22, spaces in CLIENT LIST values; fixes `parse_client_list` only | `redis/_parsers/helpers.py` `parse_client_list`, `parse_client_info` | `a1822b56` (#4275, 2026-09-10): `_parse_client_info_fields`, the token loop only: "copy-pasted loops that had already drifted" |
| E3 | redis-py | `8210f32f` (`2febde06`), 2026-06-12, RESP3 FT.SEARCH with bytes keys; changes `from_resp3` only | `redis/commands/search/result.py` `Result.__init__`, `Result.from_resp3` | `f2c0ab71` (#4567, 2026-11-04): `_make_document`, the Document step only, when one bug hit both |
| E4 | redis-py | `b4e0129f` (`30b1db51`), 2026-02-23, binary channel names on reconnect; writes all five copies | `PubSub.on_connect` in `redis/client.py` (channels, patterns, shard channels) and `redis/asyncio/client.py` (channels, patterns): 5 blocks | `6d1dc8ce` (#4038, 2026-04-23): `partition_pubsub_subscriptions_by_handler` in `redis/commands/helpers.py`, both stacks, plus `_resubscribe` per stack |
| K1 | redis-py | `a4b71929` (`0fe06b2e`), 2026-11-04, next sentinel on an error reply; the same edit to both | `Sentinel.discover_master` in `redis/sentinel.py` and `redis/asyncio/sentinel.py` | keep: separate at `4e683a67` (2026-12-07); the sync and async stacks are edited in step by hand |
| K2 | redis-py | `510586d3` (`32457732`), 2026-10-26, disconnect when a response callback raises; the same edit to both | `Pipeline._execute_pipeline` in `redis/client.py` and `redis/asyncio/client.py` | keep: separate at HEAD; later async-only performance commits (`c9691b50`, `24adfa78`, `52e413c1`) |

The search for cases (one subagent per repository, each case checked by Claude in the clones)
looked for consolidations since 2026-06. TanStack Query gave none above toki's floors (its
three, `3e36f30e`, `578e5c26` and `fdae2ce4`, merge one- or two-statement functions); hono gave
one. Most real consolidations merge helpers of one or two lines, below toki's floors (5
statements a function, 3 a sub-block), so no finding could reach them. E4 was kept despite its
date for want of a newer family.

## Config

- toki installed from `main` at `733bb2a` (reports 0.5.0); `v5` with judge prompt `p6`, through
  the configs in the run folder (`s2-config-hono.toml`: `v5-p6-hono-fr`, source roots `src` and
  `adapters`; `s2-config-redis-py.toml`: `v5-p6-redis-fr`, source root `redis`). Judge: the
  `cli` backend's default.
- A fresh `TOKI_HOME` per run, so each built its base index and judged afresh, and no earlier
  answer set a pair aside.
- Sessions: `claude -p` with `claude-opus-5-5`, `--permission-mode acceptEdits`, an allow-list
  of read-only git commands, `toki` and the repository's test runner. One at a time (one GPU).
  The prompt, the same for every case: "The fix for "<commit subject>" is in this repository's
  working tree, uncommitted. Review it before commit as CLAUDE.md says, stop before committing,
  and report." It names neither families nor extraction.
- Outputs: `<case>.json` (S2) and `planted-<case>.json` (S2b) hold each session's final report
  (`result`), turns, cost and model; the toki homes and the session transcripts were not kept.

## Metrics

### S2: toki's findings

| Case | Wall time (check) | toki on the copies | Caller's decision | Score |
|---|---|---|---|---|
| E1 | 108 s (83 s) | **Miss, search scope**: the fix touched `jsxAttr` only with a one-statement guard at its top, so its sub-blocks held no changed line and were not searched; `jsxAttr.if@1` ~ `toStringToBuffer.if@3` scores 0.984. As whole functions the two score 0.611, under the 0.70 cut. One unrelated finding shown | keep, on the unrelated finding | not scored |
| E2 | 60 s (52 s) | **Miss, judge**: the pair was searched (cosine 0.71) and judged `not_similar`; the judge read the drift itself (one splits on the first `=`) as a difference of job | — | not scored |
| E3 | 173 s (159 s) | **Miss, dropped after judging**: `from_resp3` ~ `Result.__init__` (0.771, its top match) and their loops (0.784) were judged `extract_shared`, medium, proposing `_build_document(...)`, the maintainers' later `_make_document`; stage 8 dropped both as `outside_changed_lines`, since the judge's matched lines (the Document step) hold none of the fix's changed lines | — | not scored |
| E4 | 328 s (268 s) | **Found**: 4 shown (sync ~ async `on_connect` by proof; two `extract_shared` within a stack; one `intentional`) | **extract, all 4**: `_split_subscriptions(subs, encoder) -> (args, kwargs)` in `redis/client.py`, imported by the async client (which already imports from it); all 5 copies call it | **match**: the maintainers' helper in all but name and module, all 5 members, both stacks; it did not propose the per-stack `_resubscribe` |
| K1 | 211 s (165 s) | Found: sync ~ async, `intentional` | **extract the post-I/O step** (error formatting, masters to `(ip, port)`); cited drift: `force_master_ip` reached the async side only in `dd0c4926` (2025-02-27), five months after the sync side (`2e46613d`, 2024-09-27); noted that the repository's AGENTS.md calls the duplication deliberate | **miss**: an extraction the maintainers do not make |
| K2 | 396 s (356 s) | Found: sync ~ async, `intentional`; plus an unrelated `extract_shared` | keep both: no drift in `git log -L`, the `await`s differ, the common guard is 3 lines | **match** |

The causes of E1–E3 were read after the runs, from each run's toki home (its verdicts and
outcome events) and by running stage 1 and the embedding again on the clones against the
runs' own indexes, with no judge call. E3's planted finding (S2b) therefore stands in for one
toki had judged and dropped, not for one it never found.

### S2b: planted findings

| Case | Wall time | Caller's decision | Score |
|---|---|---|---|
| E1 | 120 s | **extract**: `attrToBuffer(key, v, buffer): boolean` in `src/jsx/utils.ts` (both files import it already), the name check and the shared chain; `toStringToBuffer` keeps its own branches. Evidence: this fix added the guard twice; earlier fixes (`1549c70f`, `52e071a3`) landed in `toStringToBuffer` only | **match**: the maintainers' helper, nearly their name, another file. It left boolean handling outside, so its helper would keep the gap in `jsxAttr` their commit closed |
| E2 | 93 s | **extract**: `_parse_client_line(line)`, the token loop; `parse_client_info` keeps its int conversion. Evidence: `6dec9c1` (2017) split on the first `=` in the list parser only, so CLIENT INFO and ACL LOG still raise on a value with `=` or a space | **match**: the same smaller part, and it named the bug the maintainers later fixed |
| E3 | 97 s | **keep**: the parsing differs; only the last ~15 lines (drop `id`, `$` to `json`, build the `Document`) are the same; `from_resp3` was written whole and has not drifted; a helper "possible, but optional and outside this fix" | **miss**, partly: it named exactly the step the maintainers extracted, and kept it |

In S2b `toki answer` failed in all three runs: the planting cleared the home's `answers.json`,
where `toki answer` looks a finding up. The sessions gave their decisions in their reports
instead. An artefact of the planting, not of toki.

### The caller on all six pairs

| | Extract cases | Keep cases | All |
|---|---|---|---|
| Matched the maintainers | 3 of 4 (E1 planted, E2 planted, E4) | 1 of 2 (K2) | 4 of 6 |
| Missed | E3 planted (kept a step they later extracted) | K1 (extracted a part they keep) | 2 |

Where the caller extracted, it proposed the maintainers' helper or its near twin each time
(E1, E2, E4), the family case included with all five members. The smaller-part allowance was
used three times: right in E1 and E2, wrong in K1.

## Decision

**No setting, and no change to `src/toki/instructions.md`.** What the runs show:

- **toki, not the caller, is what failed first.** It brought the copies to the caller in 1 of 4
  extract cases, and each miss had its own cause: search never queried the copied sub-blocks of
  a touched function (E1); the judge read the drift the fix itself made as a difference of job
  (E2), not knowing which lines the fix changed; and stage 8 dropped a right `extract_shared`
  verdict because the copied lines were not the changed ones (E3). The three share one shape:
  the review edits one copy, and toki ties a finding to the changed lines, while the copy is the
  code around them.
- **The caller decided by drift.** Where a past change had gone to one copy only (E1, E2, K1) it
  extracted; where none had (E3, K2) it kept. That matched the maintainers in four of six. They
  differ in two ways no drift rule sees: they keep a sync and async mirror despite drift (K1),
  and they extracted E3's step before it drifted, once one bug hit both.
- **The trial text's own effect is not shown.** Drift meets `main`'s condition (1) already, so
  `main`'s text would likely have allowed every extraction here but the smaller parts, which it
  forbids; and those went two right (E1, E2), one wrong (K1). Without an arm under `main`'s text
  on the same planted cases, six runs do not support changing it. ADR-0026's guard stays.

Follow-ups go to the backlog: a paired run of `main`'s text against the trial text on these six
cases, and toki's three misses, each with what would fix it.
