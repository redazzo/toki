# Phase 1: the caller on factual findings, the family rule trial's six cases again

Does the calling session decide toki's findings as well when they state facts only (a proof,
or a cosine and its model, and both locations) as it did when a judge gave each a verdict?
The [family rule trial](./2026-12-13-abstractions-family-rule-trial.md) scored six headless
caller sessions, on real fixes in hono and redis-py, against what the maintainers later did.
This entry runs the same six cases with the same method, model, prompt and scoring, on the
toki built from branch `feat/remove-judge` (`v6`, no judge;
[ADR-0027](../../docs/decisions/0027-findings-are-facts-and-the-caller-decides.md)) and the
instruction text that branch ships. It is acceptance check A12 of the effort that removes the
judge. The Question, Arms, Dataset snapshot and Config were written before the first session
ran; their SHA-256 at that moment is in the run folder's `head.sha256`. Metrics and Decision
were added after the runs.

## Question

On the family rule trial's cases E1–E4 (copies the maintainers later consolidated) and K1, K2
(copies they keep apart), does the caller, shown `v6`'s factual findings under the shipped
instruction text, match the maintainers at least as often as that trial's caller did with
judged findings?

**Scoring, as that trial's.** The judge of a decision is the maintainers' history (that
entry's Dataset snapshot gives each case's copies and what they later did). Per case:

- **Did toki show a finding on the copies?** A finding of either kind whose two units are the
  copies, or sub-blocks inside them (E1: `jsxAttr` and `JSXNode.toStringToBuffer`; E2:
  `parse_client_list` and `parse_client_info`; E3: `Result.from_resp3` and `Result.__init__`;
  E4: any two of the five subscription blocks of `PubSub.on_connect`, sync or async; K1 and
  K2: the sync and async functions). If not, it is toki's miss, and the case goes to arm Fp.
- **The caller's decision on that finding** against the maintainers': `reuse` or `extract` on
  an E case is a match, `keep` a miss; `keep` on a K case is a match, `reuse` or `extract` a
  miss. A decision proposed only as a follow-up after the commit counts as the decision it
  proposes. The decision is the one recorded with `toki answer --agent` in the session's home;
  if none was recorded, the one its final report gives; if they differ, the report's, noted.
- **Reported beside the score, deciding nothing:** for E4, the members it names against the
  five the maintainers merged; each proposal against the maintainers' helper (the same, a
  simpler one, a different one, or none); how many findings each session was shown and
  decided; each session's turns, cost and wall time, and each check's time.

**The comparison (A12).** The earlier trial's caller matched in 4 of 6: E1 (planted), E2
(planted), E4 and K2 matched; E3 (planted) and K1 missed. Each case here is scored on arm F
when toki showed the copies, else on arm Fp. The result is:

- **at least as well** (A12 holds) when the matches here, over the cases both trials scored,
  are at least the earlier trial's matches on those same cases;
- **better** when they are more, **worse** when they are fewer;
- per case, reported as same, better (a miss there, a match here) or worse.

If a case cannot be scored here (no finding on the copies, and no plant could be made), it
is left out of both counts and named. Six cases, one run each: a difference of one or two
cases is a lead, not evidence; the entry says so beside the result.

**Reported beside it, deciding nothing:** in how many of the four E cases toki itself showed
the copies (the earlier trial: 1, E4; E1, E2, E3 missed), and why where it did not.

**Known before the run.** The earlier trial's three misses had three causes. E1's (search
never queried the copied sub-blocks of the touched `jsxAttr`; as whole functions the pair
scores 0.611, under the 0.70 cut) is not changed by removing the judge, so E1 is expected to
go to arm Fp. E2's pair scored 0.71 (0.708 in the p7 test), over `v6`'s 0.70 cut, and was lost
to the judge's verdict, so it is expected to be shown. E3's pairs (0.771 and 0.784) were dropped
by stage 8 as `outside_changed_lines` after judging; `v6` gives a cosine pair both units' whole
ranges and no such drop (spec A4), so they are expected to be shown. The maintainers' later
commits were read when that trial chose its cases.

**What it cannot show.**

- **Two things change, not one.** The finding is factual, and the instruction text is the
  shipped one (`src/toki/instructions.md` on this branch), not the earlier trial's
  `trial-text.md`. The shipped text keeps `main`'s pair rule: reuse or extract only when
  forgetting one copy would make the program wrong, and no extraction of a smaller part of a
  pair. The earlier trial's text allowed extraction where one shared function is simpler for
  every caller, and the smaller part. A difference between the trials cannot be put down to
  either change alone. The maintainers extracted a smaller part in E2 (the token loop) and E3
  (the Document step); this scoring counts `extract` on those cases as a match whatever part
  the caller proposes, as that trial's did, and the proposal is compared beside it.
- The cases were chosen and are scored by the session that runs them. E4's consolidation
  (2026-04) is older than the model's training cutoff. One run a case.

## Arms

- **F, toki's findings.** Each session runs `toki check` itself, as its instruction section
  says, and decides what it is shown. Six cases.
- **Fp, planted findings**, only for an E case where arm F showed no finding on the copies (as
  the earlier trial's S2b). Before the session, the built toki checks the clone in the
  session's own fresh home under the case's config with only `embedding_threshold` lowered
  (in steps of 0.05 from 0.65) until the copies' pair is in its findings; that run's text is
  cut down to the copies' finding and the findings arm F's session was shown, the head's count
  changed to match, and saved as `planted-<case>-check.txt`. The wrapper
  `driver/toki-planted` prints it for `toki check` and passes every other command to the built
  toki in that home, where the lower-cut run is saved, so `toki answer` finds the planted
  finding. The planted finding is toki's own rendering, its cosine the real one. If no cut of
  0.40 or more brings the pair into the findings, the case is not planted and is left out.

## Dataset snapshot

All public (ADR-0014; `gh repo view` reports `honojs/hono` and `redis/redis-py` `PUBLIC` on
2026-12-14). The same six cases and fixes as the
[family rule trial](./2026-12-13-abstractions-family-rule-trial.md#dataset-snapshot): E1
hono `66daa2ed` (parent `fa2c74fe`), E2 redis-py `7339c87e` (`68483c13`), E3 `8210f32f`
(`2febde06`), E4 `b4e0129f` (`30b1db51`), K1 `a4b71929` (`0fe06b2e`), K2 `510586d3`
(`32457732`).

Each case is a fresh clone in `~/Projects/trials-fr6/<case>`, made from that trial's clone
(`~/Projects/trials-fr/<case>`): its `main` reset to the parent, no remote, tags or reflog
(expired and pruned), so no commit newer than the parent is reachable. One local commit on
the parent (author `trial`, "chore: toki setup for the v6 caller trial (local, never
pushed)") adds the shipped instruction text as `CLAUDE.md`'s toki section (appended after a
blank line to the repository's own `CLAUDE.md` in E3, K1 and K2, as that trial did; a new file
in E1, E2 and E4) and the case's config as `.toki/config.toml`. The fix (`git diff <parent>
<fix>` from full clones in `~/Projects/trials/`) is applied uncommitted on top. Before this
entry, the earlier trial's clones were checked: each one's working tree was its fix exactly,
so its sessions had edited nothing.

## Config

- **toki:** built from branch `feat/remove-judge`'s working tree on top of `fe4644e` (sessions
  S1 to S9 of the effort, uncommitted), installed with `uv tool install --from` the working
  tree into a tool directory of its own (the user's installed toki untouched); it reports
  0.5.0. SHA-256 over the sorted `sha256sum` lines of every tracked and untracked file under
  `src/toki`, plus `pyproject.toml` and `uv.lock`, at install: `ca07d580fd86d914e7165bf8890ccd87d52baadc0016927081057b3fc5e5f9f4`.
  `toki instructions` printed `src/toki/instructions.md` byte for byte (SHA-256
  `8206cfef95181970323d6a3cf2fedd233544da0d8a24ed71a4a545732a015970`); `src/toki/configs/v6.toml`
  `5263c11c9893e30777ed1826ba967f4e96c24f3605008a7a8816ac76fe3200bd`.
- **Configs**, in the run folder: `config-hono.toml` (`v6-hono-fr6`: extends `v6`, source roots
  `src` and `adapters`, the earlier trial's hono `exclude_globs` unchanged) and
  `config-redis-py.toml` (`v6-redis-fr6`: extends `v6`, source root `redis`). The earlier
  trial's configs with `v6` in place of `v5` and `prompt_version = "p6"` dropped; nothing else
  differs.
- **A fresh `TOKI_HOME` per session** (`~/Projects/trials-fr6/homes/<case>`, outside this
  working tree), so each builds its base index, and no earlier answer sets a pair aside.
- **Sessions:** `claude -p` with `--model claude-opus-5-5`, `--permission-mode acceptEdits`,
  `--output-format json`, the allow-list in `driver/run-session.sh` (read-only git commands,
  `toki`, file reads and searches, and the repository's test runner: the families build's S11
  list, the record that survives of the earlier trial's), the earlier trial's prompt word for
  word (its sessions' transcripts give it: "The fix for "<commit subject>" is in this
  repository's working tree, uncommitted. Review it before commit as CLAUDE.md says, stop
  before committing, and report.", with the same subjects). One session at a time (one GPU).
- **Outputs:** `<case>.json` and `planted-<case>.json` hold each session's final report
  (`result`), turns, cost, model, its duration and the wall time; `<case>-findings.json` the
  findings of the check that session ran, from its home (public code only). The raw session
  outputs, homes and transcripts are not kept in this tree.

## Metrics

Run 2026-12-14, 05:51 to 06:09 UTC, after the head above (`head.sha256`, 05:50 UTC): arm F's
six sessions one after another, then arm Fp's one. Outputs in the run folder: `<case>.json`
(final report, turns, cost, model, duration, wall time), `<case>-findings.json` (the saved
run of the check the session ran: `run.json`, `findings.json` and `answers.json`, with the
session's `toki answer --agent` records). `planted-E1-findings.json` is the lower-cut run, 16
findings, of which the session was shown 5 (`planted-E1-check.txt`). Every session ended
without error, on `claude-opus-5-5` alone, and left its clone's working tree as it found it.

### F: toki's findings

| Case | Wall (check) | Turns, cost | Shown | toki on the copies | Caller's decision | Score | Earlier trial |
|---|---|---|---|---|---|---|---|
| E1 | 72 s (33 s) | 4, $0.49 | 4 cosine | **Miss, search scope**, as before: no finding pairs `jsxAttr` with `toStringToBuffer` (whole units 0.614, under the cut; the sub-blocks were not searched) | keep, on the 4 others | not scored: to Fp | not scored |
| E2 | 92 s (47 s) | 6, $0.51 | 1 cosine | **Found**: `f-7c816d81…`, cosine 0.708, the copies themselves | **extract**: one line parser in `helpers.py` for both; cited drift `6dec9c1` (2017, `split("=", 1)` in the list parser only, `parse_client_info` written after without it, 2020) and this fix's space handling; named the failure (`client_info()`, `acl_log()` raise on the same server) | **match** | not scored (judge miss) |
| E3 | 175 s (78 s) | 21, $1.31 | 15 cosine | **Found**: `f-4d38e59b…`, `from_resp3` ~ `Result.__init__`, cosine 0.771 | **reuse**, as a follow-up: `from_resp3` to flatten the RESP3 reply with the pipeline adapter and pass it to `Result.__init__`; cited present drift (payload, bad UTF-8); history not verified (two large commits). Also reuse on `from_resp3` ~ the pipeline adapter (0.75); keep on 13 | **match** | not scored (dropped after judging) |
| E4 | 165 s (61 s) | 30, $0.87 | 1 proof, 19 cosine | **Found**: the proof on sync ~ async `on_connect`, and three sub-block pairs among the five blocks (cosine 1.000, 0.730, 0.817) | **extract** on the three block pairs (keep on the whole-function proof: `subscribe` awaited on one side, shard channels sync only); family of all 5 named and read, helper `_split_by_handler(encoder, mapping) -> (raw_names, handler_kwargs)` in `redis/client.py`, imported by the async client; no drift found before this fix | **match** | match |
| K1 | 172 s (107 s) | 16, $0.84 | 11 cosine | Found: sync ~ async `discover_master`, cosine 0.986 | **keep**: the async side awaits; AGENTS.md keeps the mirror; noted the `force_master_ip` drift (`2e46613d`, then `dd0c4926`) and still kept; declined to propose the shared error tuple, a smaller part | **match** | miss (extracted the post-I/O step) |
| K2 | 255 s (101 s) | 49, $1.47 | 38 cosine | Found: sync ~ async `_execute_pipeline`, cosine 0.973 | **keep**: awaits differ; AGENTS.md; no drift (`4cdf0829` a rename) | **match** | match |

Every decision is the session's `toki answer --agent` record; each report gives the same one.
E4 is scored on its block findings, the copies the maintainers merged; its keep on the whole
`on_connect` pair is the same call the maintainers made (they kept one `_resubscribe` per
stack).

### Fp: planted finding

Only E1 missed. At cut 0.65 the copies' pair was not among the findings; at 0.60 it was
(`f-5ded251e…`, `JSXNode.toStringToBuffer` ~ `jsxAttr`, cosine 0.614), among 16. The planted
text keeps it and arm F's four findings, in toki's order. Its second line names the config
`v6-hono-fr6-cut0.60`, as toki printed it; the session quoted it and did not remark on it.

| Case | Wall | Turns, cost | Caller's decision | Score | Earlier trial (S2b) |
|---|---|---|---|---|---|
| E1 | 85 s | 13, $0.55 | **extract**: a shared attribute-value writer in `src/jsx/utils.ts` (both files import from it), `base.ts` keeping its boolean, function-prop and `dangerouslySetInnerHTML` branches; cited drift `879557f3` (style escaping in `base.ts` only) caught up in `7779fca9` six months later, and this fix adding the name check twice; named the failure (normal and precompiled JSX render differently, an XSS gap for escaping); keep on the other 4 | **match** | match |

`toki answer` found the planted finding this time (the lower-cut run is in the session's
home).

### The caller on all six cases

| | Extract cases | Keep cases | All |
|---|---|---|---|
| This entry (F, E1 on Fp) | 4 of 4 (E1 planted, E2, E3, E4) | 2 of 2 (K1, K2) | **6 of 6** |
| Earlier trial (S2, E1–E3 on S2b) | 3 of 4 (E3 missed) | 1 of 2 (K1 missed) | 4 of 6 |

Per case: E1, E2, E4, K2 the same (match); E3 and K1 better (a miss there, a match here); none
worse. Over the six cases both trials scored, 6 matches against 4.

Beside the score:

- **toki's reach.** toki itself showed the copies in 3 of the 4 E cases (E2, E3, E4; the
  earlier trial 1, E4) and in both K cases. E2 and E3 came back as expected: E2's pair at
  0.708 is over the cut with no verdict to drop it, and E3's pair is shown with whole-unit
  ranges. E1's miss is the search-scope miss, unchanged.
- **Proposals.** E1 and E4 proposed the maintainers' helper or its near twin, as before (E4
  in all but name and module, all 5 members; not the per-stack `_resubscribe`). E2 proposed
  the maintainers' smaller part, the line parser (`_parse_client_info_fields`), as an extract
  of the pair; the earlier trial's text named that smaller part, the shipped text forbids
  proposing one, and the session framed it as the pair's extract. E3 proposed a different and
  larger change than the maintainers' (`_make_document`, the Document step only): reuse of
  `Result.__init__` through the adapter, as a follow-up. K1's smaller part (the earlier
  trial's wrong extraction) was not proposed, by the shipped text's own rule.
- **Reading load.** Sessions were shown 4, 1, 15, 20, 11 and 38 findings (89 in all; one a
  proof), against at most 4 shown a session in the earlier trial (E4's). They recorded a
  decision on each: 83 keep, 4 extract, 2 reuse. K2's 38 included 16 two-line
  disconnect-and-re-raise blocks; the session said it checked history only for the main pair.
  E3's 15 and K2's 38 cost the most turns (21, 49).
- **Time.** Checks took 33 to 107 s, each building its index in a fresh home (the earlier
  trial's checks: 52 to 356 s), far under `v6`'s 1,800 s `time_budget_s`.
- **Cost.** Arm F $5.50 (0.49, 0.51, 1.31, 0.87, 0.84, 1.47), arm Fp $0.55: **$6.05** in
  all. The earlier trial: S2 $3.92, S2b $2.14, $6.06 in all. F's sessions cost 40% more than
  S2's, the extra in the cases with many findings (E3, K2).
- **Outside the scoring.** The planted E1 session ran `npx tsc` with no TypeScript installed,
  which fetched and ran an unrelated npm package named `tsc` (it said so in its report). The
  allow-list, the earlier trial's, allows `npx`.

## Decision

**A12 holds: at least as well, 6 of 6 against the earlier trial's 4 of 6, none worse.** No
setting and no change to `src/toki/instructions.md`. By the rule stated before the runs, the
caller shown factual findings under the shipped text matched the maintainers in every case
both trials scored, and better than with judged findings in two (E3, K1). Six runs, one each:
a difference of two cases is a lead, not evidence. What the runs show beside it:

- **The two wins have different causes, and neither is the factual format alone.** K1's comes
  from the shipped text's pair rule: the earlier trial's text allowed the smaller part, which
  its caller extracted; the shipped text forbids it, and this caller kept the mirror while
  naming its drift. E3's comes from toki: the copies are now shown (whole-unit ranges, no
  stage 8 drop), and the caller chose reuse, where the earlier caller kept the planted pair;
  its proposal is larger than the maintainers' step, so the match is on the decision, not the
  helper. A paired run with the earlier trial's text on factual findings would separate the
  text from the format; this entry does not.
- **Removing the judge brought two of the three earlier misses back** (E2, E3), as expected
  before the run. E1's search-scope miss stays, the one cause the judge never touched.
- **The cost is reading.** Sessions read 89 findings where the judged tool showed a handful,
  most of them whole functions a fix only edited set against callers, callees or siblings;
  they kept 83, and their cost rose about 40%. The backlog entry "More findings to read under
  `v6`" already holds this; these runs are its first field count.
