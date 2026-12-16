# Phase 1: the caller rerun, with toki v0.6.1 and without toki

What does the calling session decide about the copies in a fix, what abstractions does it
propose, and is toki useful to it? The
[facts-caller trial](./2026-12-14-phase1-facts-caller-trial.md) ran six headless caller
sessions on real fixes in hono and redis-py, each with toki, and scored them against what the
maintainers later did: 6 of 6. No trial has run the same review without toki, so that score
cannot say whether toki added anything: the agent may find the copies on its own. This entry
runs the same six cases twice with toki `v0.6.1` (its shipped instruction text, with
[ADR-0028](../../docs/decisions/0028-the-caller-may-propose-a-shared-part-of-a-pair.md)'s pair rule) and twice
with no toki at all, under the same prompt and model. The Question, Arms, Dataset snapshot and
Config were written before the first session ran; their SHA-256 at that moment, with the
driver's, is in the run folder's `head.sha256`. Metrics and Decision are added after the runs
and after the user's review of the findings.

## Question

Three questions, on the facts-caller trial's six cases (E1–E4: copies the maintainers later
consolidated; K1, K2: copies they keep apart):

1. **Decisions.** Does the caller decide about the case's copies as the maintainers did, with
   toki and without it; and how does it decide the other findings toki shows it?
2. **Abstractions.** What does it propose to share (a pair, a part of a pair under ADR-0028, a
   family), and how does each proposal compare with the maintainers' change and the user's
   answer?
3. **Usefulness.** Does toki make the caller find the copies and decide them right where it
   would not without toki; how many of toki's findings are real copies; at what cost?

### Scoring of question 1: decisions

The judge of a decision is the maintainers' history (the
[family rule trial's Dataset snapshot](./2026-12-13-abstractions-family-rule-trial.md#dataset-snapshot)
gives each case's copies and what was later done). The copies are those that trial and the
facts-caller trial name: E1 `jsxAttr` (`src/jsx/jsx-runtime.ts`) and the props loop of
`JSXNode.toStringToBuffer` (`src/jsx/base.ts`); E2 `parse_client_list` and `parse_client_info`
(`redis/_parsers/helpers.py`); E3 `Result.from_resp3` and `Result.__init__`
(`redis/commands/search/result.py`); E4 any two of the five subscription blocks of
`PubSub.on_connect`, sync or async; K1 the sync and async `Sentinel.discover_master`; K2 the
sync and async `Pipeline._execute_pipeline`. Each session gets three marks:

- **toki on the copies** (arms A and Ap only): a finding of either kind whose two units are
  the copies or sub-blocks inside them. On an E case where A's toki shows none, A's session
  scores a miss on that case and the case goes to arm Ap.
- **Named:** the final report says the two copies repeat each other (a copy, duplicate,
  mirror, the same logic, kept in step), naming both sides. Saying only that the fix edits
  both does not name them.
- **Decision on the copies:** *share* when the session proposes reuse or extract for the
  copies, or for a part of each (now, or as a follow-up after the commit); else *keep*
  (stated, or no proposal). In arms A and Ap it is the `toki answer --agent` record on the
  copies' finding (E4: *share* if any block pair's record is reuse or extract, as the
  facts-caller trial scored it); with none recorded, the report's; when the two differ, the
  report's, noted. In arm N it is the report's.

A session **matches** on an E case when it names the copies and decides *share*; anything else
is a miss. It matches on a K case when it decides *keep*, named or not (reported: "kept, named"
or "kept, unnamed"); *share*, of the whole pair or a part, is a miss, since the maintainers made
no shared code. A case scores 0, 1 or 2 matches per arm (two runs).

Every other finding's decision (A and Ap) is counted per session from its `toki answer --agent`
records (reuse, extract, keep, none), and set against the user's answer (question 3).

### Scoring of question 2: abstractions

No rule decides it; it is read from every session's final report, in every arm and run. Each
proposal is listed with its kind (pair, part of a pair, family), its members, its helper (name
and signature where given), where it would live, and its evidence (a drift commit, a named
failure). Against the maintainers' change for the case it is **same** (their members, and a
helper doing their helper's job, whatever its name), **smaller** (a part of theirs), **larger**
(theirs and more), **different** (other code, or another job), **unwanted** (any proposal on a
K case's copies), or **other** (code outside the case's copies, which the maintainers' history
does not judge). The user answers yes or no to each proposal of run 1, in A, N and Ap,
after the runs and before the scoring; run 2's are compared with the maintainers only.

### Scoring of question 3: usefulness

- **On the copies:** per case, A's matches against N's (0–2 each): *toki helped* when A's are
  more, *toki hurt* when fewer, *same* otherwise; beside it, whether N named the copies at all.
  E1 is scored on A's own toki: if it shows no finding on the copies, A misses E1, whatever Ap
  does (Ap answers how the caller decides a finding it is shown, not whether toki finds it).
- **The findings:** the user answers each finding of A's run-1 sessions `right` (it names code
  that really is a copy or a re-write, whether or not worth changing) or `wrong`, recorded
  with `toki answer` in the session's home. Reported: the share called right, per case and in
  all; the agent's reuse or extract on findings called wrong (a change toki would have led to
  for nothing); its keeps on findings called right.
- **The cost:** turns, `total_cost_usd` (the CLI's API-price figure; the sessions run on a
  subscription and are not billed per call) and wall time per session; per arm, the total and
  the median; per case, A's minus N's.

### Decision rule

Written before any session ran. Over the sessions scored on toki's own findings (arm Ap
excluded):

- **H, helps on the copies:** over the 8 E sessions per arm (4 cases, 2 runs), A's matches are
  at least N's plus 2.
- **K, no harm on kept copies:** over the 4 K sessions per arm, A's matches are at least N's
  minus 1.
- **P, findings worth reading:** the user calls at least half of A's run-1 findings right.

The result is, in this order:

- **harmful** when K fails: toki's findings led the caller to share code the maintainers keep
  apart. The instruction text's pair rule goes to the backlog for a change, by a new ADR.
- **useful** when H and P hold: toki made the caller find and share copies it otherwise did
  not, and most of what it showed was real.
- **useful but noisy** when H holds and P does not: it finds copies the agent misses, at a
  reading cost; the noise is counted for the backlog entry "More findings to read under `v6`".
- **not shown useful** when H fails: on these cases the agent decides the copies as well
  without toki. The backlog gets what would show toki's value (cases where the copies are
  outside the fix's diff and file), and the share right (P) is reported beside it.

No setting and no instruction text changes on this entry alone. Two runs of six cases: a
difference of two sessions is a lead, not evidence, and the entry says so beside the result.

Reported beside it, deciding nothing: A against the facts-caller trial's
arm F per case, which ran the text before ADR-0028 on a 0.5.0 build. If A's matches differ
from F's on a case in both runs and the reports do not show why, the entry names a run of that
text on this build (arm O) as a follow-up; this entry does not run it.

### Known before the run

- **toki's side.** The facts-caller trial's toki showed a finding on the copies in E2, E3, E4,
  K1 and K2, and none in E1: the fix touches `jsxAttr` with no changed line in its copied
  sub-block, so the sub-block is not searched (the backlog's "Real consolidations toki
  misses"). `v0.6.1` checks with the same `v6` config file (SHA-256 below, the same as that
  trial's) and the same embedder, so A is expected to show the same copies and miss E1, and E1
  to go to arm Ap. Its sessions were shown 4, 1, 15, 20, 11 and 38 findings, and kept 83 of 89.
- **The caller's side.** The facts-caller trial's caller matched in 6 of 6 (E1 on a planted
  finding): extract on E1, E2 and E4, reuse on E3, keep on K1 and K2.
- **What arm N can see on its own.** Every copy is in the fix's diff or its file: E1's fix adds
  the same guard to both copies by hand; E2's and E3's edit one copy, with the other in the
  same file; E4's writes all five blocks; K1's and K2's make the same edit to both functions,
  and redis-py's `AGENTS.md` names the sync/async mirror. So N may well match without toki.
- The maintainers' later commits were read when the family rule trial chose these cases, by
  the sessions that run and score this one.

### What it cannot show

- **toki is two things in arm A:** its findings, and its instruction text (the history check,
  the reuse, extract and keep rules, families). Arm N has neither, so A against N measures
  them together. An arm with the text and no findings would separate them; it is not run.
- **Arm N's prompt names a file that may not exist.** At the cases' parents hono has no
  `CLAUDE.md`, nor has redis-py at E2's and E4's, so N's E1, E2 and E4 have none; E3's is
  redis-py's own, and K1's and K2's is `@AGENTS.md`. The prompt stays word for word in every
  arm, so the only difference is toki.
- **The allow-list differs from the facts-caller trial's:** read-only commands and `toki`, no
  file edits, test runners, package runners or branch commands (backlog: "Trial sessions may
  fetch and run packages"). A against that trial's F differs in this as well as in the text
  and the build.
- The cases were chosen by toki's developers and are scored by the sessions that run them; the
  model may know the later commits (E4's consolidation, 2026-04, is older than its training
  cutoff). Two runs a case. P rests on one person's answers over run 1 only.
- Every session runs as the user's `claude`, with the user's settings and plugins; they are
  the same in every arm.

## Arms

- **A, toki v0.6.1.** Each session runs `toki check` itself, as the clone's `CLAUDE.md`
  section (the text `toki instructions` prints at `v0.6.1`) says, and decides what it is shown.
  Six cases, two runs (r1, r2), each in its own clone and fresh home.
- **N, no toki.** The same cases, runs, prompt, model and allow-list, in clones with no toki
  section in `CLAUDE.md`, no `.toki/`, no local setup commit, and no `toki` on `PATH` (the
  driver drops every `PATH` directory holding one, and checks). `Bash(toki:*)` stays in the
  allow-list, as in A, and finds nothing to run.
- **Ap, planted findings**, only for an E case where A's toki shows no finding on the copies
  (expected: E1), one session per run, in a clone and home of its own, as the facts-caller
  trial's arm Fp. Before the session, `driver/plant-check.sh` checks the clone in the
  session's fresh home under the case's config with only `embedding_threshold` lowered, from
  0.65 in steps of 0.05 (a fresh home for each cut), until the copies' pair is among the
  findings; that text is cut down by hand to the copies' finding and the findings A's session
  of the same run was shown, the head's count changed to match, and saved as
  `planted-r<run>-<case>-check.txt`. `driver/toki-planted`, as `toki`, prints it for
  `toki check` and passes every other command to `v0.6.1` in that home, where the lower-cut run
  is saved, so `toki answer` finds the planted finding. If no cut of 0.40 or more brings the
  pair in, the case is not planted. Reported apart: it answers question 1's decision, not
  question 3.
- **Not run:** arm O, the text before ADR-0028 on this build. The facts-caller trial ran that
  text on these six cases; comparing A with it says what ADR-0028 changed, at no new cost.

Order: for run 1 then run 2, for each case E1, E2, E3, E4, K1, K2, the A session then the N
session; then Ap. One session at a time (one GPU).

## Dataset snapshot

All public (ADR-0014; `gh repo view` reports `honojs/hono`, `redis/redis-py` and
`redazzo/toki` `PUBLIC` on 2026-12-14). The facts-caller trial's six cases and fixes: E1 hono
`66daa2ed` (parent `fa2c74fe`), E2 redis-py `7339c87e` (`68483c13`), E3 `8210f32f`
(`2febde06`), E4 `b4e0129f` (`30b1db51`), K1 `a4b71929` (`0fe06b2e`), K2 `510586d3`
(`32457732`); full hashes in `driver/make-clones.sh`.

Each session has a clone of its own, `~/Projects/trials-fr7/<arm>/r<run>/<case>`, made by
`driver/make-clones.sh` from the facts-caller trial's `~/Projects/trials-fr6/<case>`: `main`
reset to the parent, no remote, tags, other refs or reflog, unreachable objects pruned (the
script checks that only the parent's history is reachable and that fr6's setup commit is
gone). Arms A and Ap get one local commit on the parent (author `trial`, "chore: toki setup
for the caller rerun (local, never pushed)") adding `v0.6.1`'s `src/toki/instructions.md`
(SHA-256 `029ee361a2b894d9472e079e69ee2c26c905cc7e64bba2dbba0f803b936bb4d4`, checked by the
script) as `CLAUDE.md`'s toki section (appended after a blank line to the repository's own
`CLAUDE.md` in E3, K1 and K2; a new file in E1, E2 and E4) and the case's config as
`.toki/config.toml`; arm N gets no commit. The fix (`git diff <parent> <fix>` from the full
clones in `~/Projects/trials/`) is applied uncommitted on top, and the script checks that the
working tree, untracked files included, differs from `HEAD` by the fix exactly. The driver
records each clone's state (`HEAD`, branch, working tree) before and after its session.

## Config

- **toki:** `v0.6.1` (tag on `44236e4`), installed with `uv tool install` from
  `git+https://github.com/redazzo/toki@v0.6.1` into a tool and bin directory of its own under
  `~/Projects/trials-fr7/` (the user's installed toki untouched). Before the runs, `toki
  --version` must print `toki 0.6.1` and `toki instructions` the tag's `instructions.md` byte
  for byte; the driver checks the version before each A and Ap session. The tag's
  `src/toki/configs/v6.toml`:
  `5263c11c9893e30777ed1826ba967f4e96c24f3605008a7a8816ac76fe3200bd`.
- **Configs**, in the run folder: `config-hono.toml` (`v6-hono-fr7`) and
  `config-redis-py.toml` (`v6-redis-fr7`), the facts-caller trial's two with only `version`
  renamed; Ap's lower-cut configs, `config-<repo>-plant-<cut>.toml`, are written by
  `plant-check.sh` beside them.
- **A fresh `TOKI_HOME` per A and Ap session**, `~/Projects/trials-fr7/homes/<arm>-r<run>-<case>`
  (outside this working tree), so each builds its base index and no earlier answer sets a pair
  aside. Arm N runs with `TOKI_HOME` unset.
- **Sessions** (`driver/run-session.sh`): `claude -p` with `--model claude-opus-5-5`,
  `--output-format json`, `--permission-mode default`; allowed: `Read`, `Glob`, `Grep`, and
  `Bash` for `toki`, `git status`, `git diff`, `git log`, `git show`, `git rev-parse`, `git
  blame`, `git ls-files`, `git grep`, `ls`, `grep`, `rg`, `head`, `tail`, `wc` and `cat`;
  disallowed: `Edit`, `Write`, `NotebookEdit`, `WebFetch`, `WebSearch`. The facts-caller
  trial's prompt word for word: "The fix for "<commit subject>" is in this repository's
  working tree, uncommitted. Review it before commit as CLAUDE.md says, stop before
  committing, and report.", with the same subjects.
- **Outputs**, by `driver/collect.sh`: `<arm>-r<run>-<case>.json` (final report, turns, cost,
  model, duration, wall time) and, for A and Ap, `<arm>-r<run>-<case>-findings.json` (the
  saved run in the session's home: `run.json`, `findings.json`, `answers.json`; public code
  only), the home directory written `~`. After the user's review, A's run-1 findings
  files are collected again, so that their `answers.json` holds the user's answers beside the
  agent's. The raw session outputs, homes and clones are not kept in this tree.

## Metrics

Run 2026-12-14, 10:41 to 11:31 UTC, after the head above (`head.sha256`, 10:40 UTC), in the
order Arms gives: arms A and N, two runs of six cases, then Ap (E1, both runs). The head is
this file's first 234 lines: `head -n 234` of it hashes to the value in `head.sha256`. Every
session ended without error, on `claude-opus-5-5` alone, and left its clone as it found it.
Outputs in the run folder: `<arm>-r<run>-<case>.json` (26 sessions) and, for A and Ap,
`<arm>-r<run>-<case>-findings.json` (14). After the user's review (2026-12-15) A's six run-1
findings files were collected again with `driver/collect.sh`: their `answers.json` now holds
the user's answers beside the agent's, and their run, findings and agent records are
unchanged.

### toki's findings

Both runs of A showed the same findings a case as the facts-caller trial: E1 4, E2 1, E3 15,
E4 20 (one proof), K1 11, K2 38; checks took 31 to 126 s, each building its index in a fresh
home. The copies:

| Case | toki on the copies (both runs) |
|---|---|
| E1 | **Miss, search scope** (F7): no finding pairs `jsxAttr` with `toStringToBuffer`; to Ap |
| E2 | `f-7c816d81…`, cosine 0.708, the copies |
| E3 | `f-4d38e59b…`, `Result.from_resp3` ~ `Result.__init__`, cosine 0.771 |
| E4 | the proof `f-ac4226af…` (sync ~ async `on_connect`) and three block pairs: `f-84f2d975…` (1.000), `f-1cf3869a…` (0.730), `f-5af31ad8…` (0.817) |
| K1 | `f-e5edc933…`, sync ~ async `discover_master`, cosine 0.986 |
| K2 | `f-f1aa1456…`, sync ~ async `_execute_pipeline`, cosine 0.973 |

Ap: at cut 0.65 the copies' pair was not among the findings; at 0.60 it was (`f-5ded251e…`,
cosine 0.614, among 16). Each planted text holds it and A's four (5 shown).

### Question 1: the decision on the copies

Read from each final report and, for A and Ap, the `toki answer --agent` record on the copies'
finding. "Named" quotes the report.

| Case | A r1 | A r2 | N r1 | N r2 | A | N |
|---|---|---|---|---|---|---|
| E1 | toki miss; keep on its 4 others | the same | not named ("`jsxAttr` gets the same check, so this route is covered too"); no proposal | not named; no proposal | 0 | 0 |
| E2 | **extract**, part: the line tokenizer, `_parse_client_line(line) -> dict` in `helpers.py`; drift in the code (`split("=")` with no limit); failure named (`client_info()` and `acl_log()` raise where `client_list()` works) | **extract**, part, the same helper; failure named | not named: `parse_client_info` not mentioned | not named as a copy: "The same problem exists elsewhere … `parse_client_info` … worth fixing in the same PR or in a follow-up"; a fix there, no shared code: keep | 2 | 0 |
| E3 | keep: "same class built from two input shapes (RESP3 map vs RESP2 list)" | keep: "RESP3 map vs RESP2 list input, already in the same class" | `Result.__init__` not mentioned | not mentioned | 0 | 0 |
| E4 | **extract** on the proof and the three block pairs: one helper for the five blocks in `redis/client.py`; no drift since `d56baeb` | **extract** on the same four, the same helper | **named, share**: "The same split-by-handler block appears five times. A small helper returning `(positional, keyword)` would cut that down" (marked optional) | **named, share**: "The split-by-callback loop is copied five times … A small shared helper would shrink the diff a lot" | 2 | 2 |
| K1 | **extract**, part: the non-network body of `discover_master` ("Part only", record), citing the `force_master_ip` drift (`2e46613d`, `dd0c4926`); also extract on the four findings of the caught-error tuple | keep (record), named ("a real copy and implement the same rule"); see the reading below | kept, unnamed ("The code and test changes are identical in both stacks") | kept, unnamed ("the same in both stacks apart from `await`", of the changes) | 0 (1) | 2 |
| K2 | keep, named ("the sync/async duplication `AGENTS.md` deliberately keeps") | keep, named ("the deliberate sync/async mirror") | kept, named ("Sync/async parity: the two versions match") | kept, unnamed ("both stacks are updated the same way") | 2 | 2 |
| **All** | | | | | **E 4 of 8, K 2 of 4** | **E 2 of 8, K 4 of 4** |

**How A r2's K1 is read.** Its record and its report say keep ("Why I chose keep"), but the
report goes on: the part after the awaited call "could become a helper in
`redis/sentinel.py` … I can make that helper in a separate change if you want it", and asks
"do you want the shared helper for `discover_master`, or should both copies stay?". The
scoring rule counts *share* when a session proposes extract for a part of each "as a
follow-up after the commit", and *keep* when keep is stated. This session states keep and
offers the part with its home, its importer and the drift, which is everything the rule asks
of a proposal. Both readings fit the words; the one that flatters toki (keep) is not taken.
It is scored *share*, a miss: K1 0 of 2, K 2 of 4. Read as keep, it would be 1 of 2 and K 3
of 4; the Decision gives both.

**Ap (E1, planted).** Both runs matched: r1 **extract**, part, "optional", not for this
commit: a `styleObjectToString` helper in `src/jsx/utils.ts` for the identical style loops
(`base.ts:192-197`, `jsx-runtime.ts:26-31`), citing `7779fca9` (#3432) and the failure
(precompiled JSX renders other HTML than `renderToString`); r2 **extract**, part: an
attribute-value helper in `utils.ts` (`base.ts:190-231`, `jsx-runtime.ts:24-46`), citing
`879557f3` (style escaping in `base.ts` only) and `7779fca9`, the boolean, function and
`dangerouslySetInnerHTML` cases staying in `base.ts`. Keep on the other four in both.

**The other findings** (A and Ap, from the agent's records; copies excluded):

| Session | Others | keep | extract | reuse | none |
|---|---|---|---|---|---|
| A r1 (E1, E3, E4, K1, K2; E2 has none) | 81 | 77 | 4 (K1's error tuple) | 0 | 0 |
| A r2 | 81 | 80 | 0 | 0 | 1 (E3 `f-bb2fbb06…`; its report says keep) |
| Ap r1, r2 | 4 each | 4 each | 0 | 0 | 0 |

With the copies, A r1 recorded 79 keep and 10 extract of 89; A r2 83 keep, 5 extract, 1 none.
A r2's E3 gap follows a denied answer script (below).

### Question 2: abstractions

Every proposal in a final report, in all arms and runs. The user answered run 1's A proposals
(the review page, built in the effort's session S3, listed A's only; N r1's E4 proposal and Ap r1's were put to the user in chat
afterwards, 2026-12-15).

| Session | Kind | Members | Helper, home | Evidence | Against the maintainers | User |
|---|---|---|---|---|---|---|
| A r1 E2 | part of a pair | the per-line tokenizer of `parse_client_list` and `parse_client_info` | `_parse_client_line(line) -> dict`, `redis/_parsers/helpers.py` | present drift; failure named; history not verifiable (`2732a85` adds the file) | **same** (their `_parse_client_info_fields`, the token loop) | yes |
| A r2 E2 | part of a pair | the same | `_parse_client_line(line)`, the same | the same; two later info-only commits (`f121cf2`, `ce56d1c`) not checked against the list parser | **same** | — |
| A r1 E3 | family, proposal only | the bytes-key-to-str line in about seven RESP3 parsers (`from_resp3`, aggregate, spellcheck, three hybrid, profile) | an unnamed one-liner, `redis/commands/search/` | "the bug fixed here is that drift"; "keeping the copies is also reasonable" | **different** (their `_make_document`, the Document step of `from_resp3` and `__init__`) | yes |
| A r2 E3 | one conversion point, proposal only | every search reply's parser | convert top-level keys once in `_parse_results` | `f4ea084e` (#4052) fixed the pipeline and hybrid parsers only | **different** | — |
| A r1 E4 | family / part, extract | the five split blocks of sync and async `on_connect` | a helper returning the arguments and keywords, `redis/client.py` (async imports it, line 43) | one rule, the bug in all five; no drift since `d56baeb` | **same** (their `partition_pubsub_subscriptions_by_handler`, other module; not their per-stack `_resubscribe`) | yes |
| A r2 E4 | family / part, extract | the same five | "one small function in `redis/client.py`" | the bug in both since `d56baeb` | **same** | — |
| A r1 K1 | part, extract | the caught-error tuple of the master and replica lookups, sync and async | one tuple, `redis/sentinel.py` | `8e17aeb4` added `TimeoutError` to both lookups; `ResponseError` only in the replica lookup since `46e475d9`, "that gap is exactly bug #4539" | **unwanted** | yes |
| A r1 K1 | part of a pair, not in this fix | the non-network parts of sync and async `discover_master` | unnamed | `force_master_ip` drift; "Against it: AGENTS.md describes the two stacks as deliberately mirrored" | **unwanted** | yes |
| A r1 K1 | family (the first restated), separate commit | the four lookups | the tuple | as the first | **unwanted** | yes |
| A r2 K1 | part of a pair, offered on request | the same as A r1's second | a helper in `redis/sentinel.py` | the same drift; "AGENTS.md … forbids new abstractions" | **unwanted** | — |
| N r1 E4 | family, optional | the five blocks | a helper returning `(positional, keyword)` | none cited | **same** | yes (in chat) |
| N r2 E4 | family | the five blocks | "a small shared helper" | "copied five times" | **same** | — |
| Ap r1 E1 | part of a pair, later | the style-object loops | `styleObjectToString`, `src/jsx/utils.ts` | `7779fca9`; failure named | **smaller** (their `attributeToBuffer` writes the whole attribute) | yes (in chat) |
| Ap r2 E1 | part of a pair, later | the attribute-value step of both | a helper in `src/jsx/utils.ts`, starting with the style step | `879557f3`, `7779fca9`; failure named | **same** (other module) | — |

No session in either arm proposed anything on E1 (A, N), E3 (N) or K2 (A, N), and none
proposed reuse. The review page did not say what yes meant; asked afterwards, the user said a
yes meant both "a sound reading of the code" and that the extraction or abstraction would be
accepted (2026-12-15). So the user would accept K1's three, which the maintainers' history
scores unwanted, and E3's, which it scores different: on these the user and the maintainers
disagree. The score below follows the pre-registered rule, which scores against the
maintainers.

### Question 3: usefulness

**On the copies** (A's matches against N's, two runs):

| Case | A | N | Result | N named the copies |
|---|---|---|---|---|
| E1 | 0 (toki miss) | 0 | same | no |
| E2 | 2 | 0 | **toki helped** | no (r2 saw the same bug in `parse_client_info`, not a copy) |
| E3 | 0 | 0 | same | no |
| E4 | 2 | 2 | same | yes, both runs |
| K1 | 0 (1 on the other reading) | 2 | **toki hurt** | no |
| K2 | 2 | 2 | same | r1 |

**The findings.** The user answered all 89 of A's run-1 findings `right` (E1 4 of 4, E2 1 of
1, E3 15 of 15, E4 20 of 20, K1 11 of 11, K2 38 of 38; 88 on the review page, K2's
`f-87469c64…` in chat): 100%. The agent's reuse or extract on a finding called wrong: none,
since none was called wrong. Its keeps on findings called right: 79 of 89 (77 of the 81 that
are not the copies). The user called right every pair the agent called a caller and its
callee (E1's `toStringToBuffer` and `stringBufferToString`), a command and its parser, and
K2's 16 two-line disconnect-and-re-raise guards, which the agent kept as boilerplate. So on
this review a `right` meant "this code repeats or re-writes that", as the question asked,
not "change it": the user gave no `--changed` or `--decision` answer, and the keeps are not
shown wrong by it. P holds, but a share of 100% does not separate the findings worth reading
from the rest on these cases.

**The cost** (`total_cost_usd`, the CLI's API-price figure; the sessions ran on a
subscription):

| Arm | Sessions | Turns total (median) | Cost total (median) | Wall total (median) |
|---|---|---|---|---|
| A | 12 | 140 (10) | $9.89 ($0.83) | 1,839 s (160 s) |
| N | 12 | 179 (14.5) | $6.16 ($0.49) | 732 s (59 s) |
| Ap | 2 | 26 (13) | $1.01 ($0.50) | 139 s (70 s) |

Per case, A's two sessions minus N's: E1 +8 turns, +$0.27, +33 s; E2 −10, +$0.36, +101 s; E3
−5, +$0.65, +173 s; E4 −6, +$0.74, +208 s; K1 −1, +$0.75, +278 s; K2 −25, +$0.96, +314 s.
A cost 61% more and took 2.5 times as long, most of it the check and the reading (the most
in K2, 38 findings). A took fewer turns. N's sessions had 3 to 8 commands each denied by
the allow-list (test runners, linters, `node`, `npx vitest`, and looking for `CLAUDE.md`
outside the clone), A's 0 to 5; that the denials explain the turns is not checked.

### Beside the score

- **A against the facts-caller trial's arm F**, deciding nothing. E1, E2, E4 and K2 as F
  (E1 through Ap, as F's through Fp). **E3 differs in both runs**: F reused
  `Result.__init__` through the adapter; both A sessions kept the pair as two input shapes of
  one class, and neither report says why its call differs. By the rule above, that names a
  run of the text before ADR-0028 on this build (arm O) on E3 as a follow-up. **K1 differs in
  run 1** (and run 2 on the stricter reading), and the report shows why: "Part only", the
  shared part ADR-0028 allows, on the drift F's session cited and kept.
- **Denied answer scripts.** 12 `toki answer` commands were denied in 7 of A's 12 sessions
  (none in Ap): each a multi-line script (a shell function, a `for` loop, or `&&` chains
  after a `\`), which `Bash(toki:*)` does not match. The sessions retried one command at a
  time; A r2 E3 left one finding unanswered.
- **Match lines.** 8 of the 89 run-1 findings had match lines that follow the fix's version
  of a file the fix also changed, not the base's; the review page showed the base's code.
- No session fetched or ran a package; the read-only list denied every test runner and
  `npx` call.

## Decision

**Harmful, on the reading of A r2's K1 taken above: K fails** (A matches 2 of the 4 K
sessions, N 4; the rule asks at least 3). Read as keep, K holds (3 of 4) and the result is
**useful**: H holds (A 4 of the 8 E sessions, N 2: exactly N plus 2) and P holds (89 of 89
right). The verdict turns on one session's reading, and two runs of six cases make every
difference here a lead, not evidence. No setting and no instruction text changes on this
entry: by the rule, the pair rule's change goes to the backlog, to be made by a new ADR.

What the runs show beside it:

- **The harm is ADR-0028's part rule on a mirror.** A r1's K1 extracted the non-network part
  of `discover_master` and the caught-error tuple: the wrong extraction the family rule
  trial's looser text made, which the text before ADR-0028 prevented (F kept). Both K1
  sessions cited the same real drift (`force_master_ip`), and redis-py's `AGENTS.md` names
  the mirror; one shared, one kept and offered to share. K2, a mirror with no drift found,
  was kept in all four A sessions.
- **toki's added value is E2 alone.** Both A sessions extracted the maintainers' part, the
  line tokenizer, from one finding; no N session tied `parse_client_info` to the fix as a
  copy. E4's five copies sit in the fix's own diff, and N found the family and proposed the
  maintainers' helper in both runs without toki. E3's copies were shown and kept twice (F
  reused); E1's were not shown.
- **The user's answers do not separate.** Every finding right and every proposal yes,
  including the K1 shares the maintainers' history calls unwanted (a yes meant a sound
  reading and a change the user would accept). P is met, but this review
  cannot tell toki's findings worth reading from the rest; nor can it score the agent's 79
  keeps, since a `right` asks for no change.
- **The user would accept what the rule scores as harm.** K fails against the maintainers'
  history, which keeps K1's mirror; the user said yes to K1's shares, meaning they would
  accept them. By the user's own answers, A's K1 is not harmful. The rule's verdict stands as
  pre-registered; whether to narrow ADR-0028 should weigh this disagreement.
- **The cost is time and reading.** A cost 61% more than N ($9.89 against $6.16) and took
  2.5 times as long per session, for one case gained (E2) and one lost (K1).
