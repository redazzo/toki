# Hash proof: `p1` against `p1` told what the hash proved, paired

The judge half of the hash-proof plan (backlog "Prove copies by normalised hash before the
judge"), after [its yield and cost](./2026-12-03-fragment-hash-proof-yield.md) passed with
runs of 4 statements at a floor of 30 named nodes. Does telling the judge that an equal hash
proved a copy make it call more of the copies worth acting on actionable, without calling
more of the others actionable? On branch `feat/hash-proof`, on top of `318d9a7`. The
Question, the Arms, the Dataset snapshot and the Config, with the hashes of the scripts and of
the request templates, were committed before any held-out pair was judged; Metrics and
Decision were added after the run.

## Question

[The judged run](./2026-12-03-phase1-floor-judged.md) found that `p1` called 12 of the 14
newly found worth copies `intentional`, too small to share; [`p3`](./2026-12-02-judge-prompt-p3.md)'s
wording moved such copies to `not_similar`, not to actionable. A hash proves the copy, which
no wording could; this entry measures whether the judge, told so, separates worth from not
worth better than `p1`. It does not change `p1`'s system text: only the request differs
(decision D3 of the effort), so the system prompt a later `p4` sends is `p1`'s byte for byte.

**Pairs.** `fragments-real-v1`'s held-out `duplication` cases (decision D6: 106, with labels
written and audited before any judge read them) whose plant patch a run hash proves, by
[hash proof](./2026-12-03-fragment-hash-proof-yield.md)'s run arm on each synthetic base: runs
of 4 statements cut from functions and sub-blocks, both spans at 20 named nodes or more (every
run that entry's run arm found; the 30 it picked is a slice below), a match whose unit the diff
replaces left out, and a hit right when the index span overlaps the case's original and the
diff span its planted lines (`runner.is_right`). **97** are proven (58 labelled worth, 39 not);
the 9 not proven, which the told arms could tell nothing, are not judged: typeorm-d000,
mikro-orm-d052, -d058, -d063, ionic-framework-d053, -d061, -d075, -d076, -d107 (4 worth). The
collection agrees case by case with that entry's `reached` at run@20, or the script stops.

| Repository | Proven held-out duplications | Worth | Not worth |
|---|---|---|---|
| typeorm | 33 | 19 | 14 |
| mikro-orm | 29 | 20 | 9 |
| ionic-framework | 35 | 19 | 16 |
| **All** | **97** | **58** | **39** |

The pair each case puts to the judge is the two functions its best right hit sits in (most
named nodes, then place): the diff's function at the head, the index function at the base,
shown whole as stage 7 shows units. Its **proof** is the lines its right hits between those
two functions cover at the same offset, `verbatim` when their token texts are equal and else
`renamed`, with the identifier and literal tokens that differ, in order, each pair once. The
pairs are named, with their units' code and proofs, in
[runs/2026-12-03-judge-prompt-hash-proof/items.json](./runs/2026-12-03-judge-prompt-hash-proof/items.json)
(SHA-256 below); `held_out` items only are judged.

**Arms.** All three are one call through `experiments/llm.py` (backend `cli`), with `p1`'s
system text, `config/v1.toml`'s model (`claude-sonnet-5-5`) and effort (`medium`), the
package judge's schema (`response_schema`) and answer checks (`parse_judgement`). An answer
from another model counts as a failed call.

- **`p1`**: the package's request as stage 7 sends it under v1 (`request_text`): the four
  verdicts, ranges asked (alignment is off), both units.
- **`told`**: the same request with ranges not asked (A7) and a proof line before the units
  (D3), from the templates below; all four verdicts allowed.
- **`told_strict`**: as `told`, but on a `verbatim` proof `not_similar` is ruled out (D8,
  the backlog's form): the line ends with the strict sentence and the allowed verdicts and
  schema leave it out. On a `renamed` proof it sends `told`'s request word for word, so it
  takes `told`'s calls there rather than asking again.

The **request templates** (`experiments/hash_proof_judge.py`; `{new}` and `{match}` are line
ranges `a-b`; `{differs}` lists up to 12 pairs as `` `x` -> `y` ``, each token cut to 40
characters, then "and N more"):

- `told_verbatim`: "Proven copy: lines {new} of the new unit and lines {match} of the match
  unit are identical token for token (comments and layout aside); an equal hash of their
  tokens shows it. This is a fact about the code, not a similarity score. Whether the copy is
  worth acting on is still yours to decide, but its size is no reason to answer intentional:
  a short copy, or one that a helper would shorten by only a few lines, is still a copy.
  Answer intentional only for a design reason, as that verdict's definition describes."
- `told_renamed`: "Proven copy: lines {new} of the new unit and lines {match} of the match
  unit are identical after identifiers and literals are abstracted; an equal hash of their
  normalised tokens shows it. They have the same statements in the same order, and differ
  only in these identifiers and literals (new -> match): {differs}. Whether the code does the
  same thing with those names and values is yours to judge." followed by the same size
  sentences.
- `strict_verbatim`, appended in `told_strict` to a verbatim line: "Because the lines are
  identical, not_similar is not allowed for this pair."

**How the wording was written.** From the development part only (decision D3's caution): no
judge reason on a held-out pair was read before this entry was committed. Two dry runs on
development pairs, one call each, came first; their calls are under
`runs/2026-12-03-judge-prompt-hash-proof/dry-run-1/` and `dry-run-2/` and are not part of the
result. Dry run 1 (the first 10 development items, 25 calls) used a first draft whose size
sentence read only "Whether the copy is worth acting on is still yours to decide, but size
alone is no reason to answer intentional for a proven copy." The judge, told, still set short
worth copies aside as "a tiny dispatch idiom", "small boilerplate, and a helper would save
little" (typeorm-d029, -d040), and moved two `not_similar` answers to `intentional`; so the
size sentence was rewritten to name those readings and point to the verdict's own
definition. Dry run 2 (the first 20 development items, 50 calls) checked the rewritten line:
on one call each, `told` was actionable on 3 worth pairs `p1` was not (typeorm-d040,
mikro-orm-d003, -d004) and on no not-worth pair; it still set some short worth copies aside as
`intentional` ("could diverge"), and moved 4 not-worth `not_similar` answers to
`intentional`. Nothing more was changed, so as not to fit the wording to the development
pairs.

**Rule** (decision D4's S2 half; constants in `experiments/hash_proof_judge.py`). 3 calls a
pair and arm; a pair is actionable under an arm when more than half of its 3 calls answer
`reuse_existing` or `extract_shared` (`prompt_check.majority`). A call with no answer (an
error, a refusal, a timeout, another model) is asked again, 2 tries in all
(`sweep_judge.TRIES`); a call still missing counts as **not actionable on a worth pair and as
actionable on a not-worth pair**, in every arm. For each told arm against `p1`, on the 97
pairs:

- **pass** when the told arm makes **more of the 58 worth pairs actionable than `p1`**, the
  **95% interval of the paired difference** (the told arm's share of worth pairs actionable
  minus `p1`'s, Newcombe's 1998 method 10 score interval for paired proportions) lies
  **above 0**, and it makes **at most 1 more of the 39 not-worth pairs actionable** than `p1`;
- **inconclusive** when the first and last hold but the interval's lower end is 0 or below;
- **fail** otherwise (no more worth pairs, or 2 or more extra not-worth pairs).

**Two arms (D8): the rule is tried twice.** The outcome is **pass** when either told arm
passes, else **inconclusive** when either is, else **fail**. Of passing arms, the pick has the
most worth pairs actionable less not-worth pairs actionable; a tie goes to `told_strict`, the
backlog's form. Trying the rule on two arms raises the chance that one passes by luck; the
log reports each arm's 97.5% interval beside its 95% one (a Bonferroni reading over two
arms), but the rule rules on the 95% interval as decision D4 set it. An inconclusive outcome
counts as a fail at the gate (A1): the next session then writes a stop record.

**Slices**, reported apart, not ruled on (D6; each case is marked in `items.json`):

| Slice | Pairs | Worth | Not worth | What it is |
|---|---|---|---|---|
| `drops` | 25 | 10 | 15 | the held-out spec-F4 drops: what runs add over the cosine path |
| `unit20` | 31 | 23 | 8 | the whole-unit slice: cases the unit arm reached at floor 20 |
| `run30` | 71 | 47 | 24 | cases the run arm reaches at the picked floor 30 |
| `verbatim` / `renamed` | 26 / 71 | 19 / 39 | 7 / 32 | by the proof's form |

The proof's form is the hash's, from the tokens; it differs from the set's `form` (lines
compared ignoring indentation) on 5 held-out cases.

**Reported, not ruled on:** per arm, the call-level verdicts; per slice and told arm, the
paired tables for worth and not-worth pairs; the pairs short of answers; failed calls. The
judge's reasons on held-out pairs are not read for this entry's Decision, so they stay unread
for a later prompt, apart from what the counts show.

## Arms

As in the Question, run by `experiments/hash_proof_judge.py` (`experiments/README.md`, "Hash
proof"): `--judge --part held_out` (resumable from `calls-held_out.json`), then `--summary
--part held_out`. Changed in shared code for it: `llm.make_ask` takes an effort and both
backends pass it on (it was never sent before, so v1's `medium` now reaches the CLI as the
package judge sends it); `sweep_judge.run_layer` takes a budget; `sweep_judge.is_limit` counts
only the CLI adapter's own failures that name a limit, not a quoted model reply that says
"limit" (the backlog's "Before building hash proof"). The scripts, the code they measure and
call, and the pairs were frozen before the held-out run (SHA-256):

- `experiments/hash_proof_judge.py` `a33b4cf16ceb70fe7c7efd766e5fac8040744b49b35ebfec8055378c0af4a378`
- `experiments/hash_proof.py` `6629db78896a59f25603b64f55c6d95f41b81bdfe4ad7da5b5723793c5a05421`
- `experiments/statement_runs.py` `620faa736854d5d2a97c41c3a1f87dccb8646e1572c2e3fbc42c25b11a87d079`
- `experiments/llm.py` `415ec9b7ea47531ad5219ac026fe9334ba8d5d0331863d2c563a0b1596e92d59`
- `experiments/sweep_judge.py` `7ba07909248ab1ce5305aa7edb47d033f32af8c18b8caa528e4f9b19fae65ea9`
- `experiments/prompt_check.py` `9a83083369a16bd476818aa3721e125f8867d4903317785e721b160707a3cd23`
- `src/yotadiff/adapters/claude_judge.py` `dee4512035e0ad5ebd1fbf6176886674ffbc5b299c151bb4c12ae87b10722144`
- `src/yotadiff/adapters/claude_cli.py` `14a9b91cdc15eba9e6555b78e8bf4800e3f63e6efd52938e1776dacae1011e08`
- `src/yotadiff/stages/prepare.py` `0f6b52f8fca07330c885f3ab701044b83adde40dd5ddc8ad957d8a1e04e25084`
- `src/yotadiff/stages/map_units.py` `bba5b39a744862d71c4b0107434e31ca260c71aa6f8d2683330c6344acde2fc0`
- `src/yotadiff/adapters/ts_parser.py` `7172baaca372e241b50c2494a0110ddc171bc3dca83fa49f34b68115e70f77ad`
- `config/v1.toml` `6707fab0ed0998da83b1d7239d89be15fc9f5b915b11edc789484ac379d7478b`
- `experiments/logs/runs/2026-12-03-judge-prompt-hash-proof/items.json` `ae4061b37ecea6a5e9bcfba1294304563693738b690683bee212ac2597c127fe`

The request templates, each as the UTF-8 text of its constant (SHA-256; S8's `p4` request is
checked against these):

TEMPLATE_- `experiments/hash_proof_judge.py` `a33b4cf16ceb70fe7c7efd766e5fac8040744b49b35ebfec8055378c0af4a378`
- `experiments/hash_proof.py` `6629db78896a59f25603b64f55c6d95f41b81bdfe4ad7da5b5723793c5a05421`
- `experiments/statement_runs.py` `620faa736854d5d2a97c41c3a1f87dccb8646e1572c2e3fbc42c25b11a87d079`
- `experiments/llm.py` `415ec9b7ea47531ad5219ac026fe9334ba8d5d0331863d2c563a0b1596e92d59`
- `experiments/sweep_judge.py` `7ba07909248ab1ce5305aa7edb47d033f32af8c18b8caa528e4f9b19fae65ea9`
- `experiments/prompt_check.py` `9a83083369a16bd476818aa3721e125f8867d4903317785e721b160707a3cd23`
- `src/yotadiff/adapters/claude_judge.py` `dee4512035e0ad5ebd1fbf6176886674ffbc5b299c151bb4c12ae87b10722144`
- `src/yotadiff/adapters/claude_cli.py` `14a9b91cdc15eba9e6555b78e8bf4800e3f63e6efd52938e1776dacae1011e08`
- `src/yotadiff/stages/prepare.py` `0f6b52f8fca07330c885f3ab701044b83adde40dd5ddc8ad957d8a1e04e25084`
- `src/yotadiff/stages/map_units.py` `bba5b39a744862d71c4b0107434e31ca260c71aa6f8d2683330c6344acde2fc0`
- `src/yotadiff/adapters/ts_parser.py` `7172baaca372e241b50c2494a0110ddc171bc3dca83fa49f34b68115e70f77ad`
- `config/v1.toml` `6707fab0ed0998da83b1d7239d89be15fc9f5b915b11edc789484ac379d7478b`
- `experiments/logs/runs/2026-12-03-judge-prompt-hash-proof/items.json` `ae4061b37ecea6a5e9bcfba1294304563693738b690683bee212ac2597c127fe`

## Dataset snapshot

- `fragments-real-v1` (`experiments/datasets/fragments-real-v1/`, checked against its
  `manifest.json` by the script): typeorm `1.1.3` @ `7a2707cb`, mikro-orm `v7.2.13` @
  `0b67de86`, ionic-framework `v9.0.14` @ `0bd03908`, each at its synthetic base.
- [hash proof's yield outputs](./runs/2026-12-03-fragment-hash-proof-yield/) for the
  `unit20` and `run30` marks and the check on `reached`; the F4 drops from
  `runs/2026-12-03-phase1-floor-search/floor5/`.

All three repositories are public, and the only code sent to a model goes through
`experiments/llm.py` (ADR-0014).

## Config

`config/v1.toml` (version `v1`): `judge_model`, `judge_effort` and `prompt_version` (`p1`)
for the arms, and stage 2's settings for the hashes, with F4's statement floors at 1 for
hashing.

## Metrics

One run of 2026-12-03 through the `claude` CLI, about 15 minutes for 660 calls (4 at a time),
after the pre-registration commit `4275e70`. Every call answered on its first try, every
answer came from `claude-sonnet-5-5`, and no pair is short of an answer, so the missing-answer
reading changed nothing. The frozen files matched the hashes above after the run. Outputs in
[runs/2026-12-03-judge-prompt-hash-proof/](./runs/2026-12-03-judge-prompt-hash-proof/):
`calls-held_out.json` (every attempt, SHA-256
`dcae381a12560c04180b0db3cfae908920cfdd2eb811d79d41eb6b3fb21b2334`) and `summary-held_out.json`
(`7d6d654ff1ee14ab900d3cad886f038f65c31c3e7e527f32c839e1a82d79c3ac`).

**The rule.** `outcome` is `pass`, and the arm it picks is **`told_strict`**: `told` is
inconclusive, `told_strict` passes.

| Arm against `p1` | Worth actionable (of 58), told / `p1` | Gained / lost | Paired difference, 95% interval | 97.5% interval | Not worth actionable (of 39), told / `p1` | Ruling |
|---|---|---|---|---|---|---|
| `told` | 22 / 17 | 9 / 4 | [−0.033, 0.202] | [−0.050, 0.218] | 2 / 1 | inconclusive |
| **`told_strict`** | **30 / 17** | **14 / 1** | **[0.104, 0.333]** | **[0.087, 0.347]** | **2 / 1** | **pass** |

`told_strict` also clears the 97.5% interval, so the pick does not rest on trying the rule
twice. The one more not-worth pair is the same under both told arms: typeorm-d067, a renamed
proof, actionable when told and not under `p1` (at the bar of 1). The other not-worth pair
actionable, ionic-framework-d096 (verbatim), is so under all three arms. `told_strict` loses
one worth pair `p1` had (mikro-orm-d021).

**Slices** (worth actionable, told / `p1`, with gained / lost; not worth actionable, told /
`p1`):

| Slice | Pairs (worth / not) | `told` worth | `told_strict` worth | `told_strict` 95% interval | Not worth, both told arms / `p1` |
|---|---|---|---|---|---|
| `drops` (the spec-F4 drops) | 10 / 15 | 4 / 2 (3 / 1) | 5 / 2 (3 / 0) | [0.011, 0.528] | 0 / 0 |
| `unit20` (whole units) | 23 / 8 | 12 / 9 (4 / 1) | 14 / 9 (5 / 0) | [0.048, 0.361] | 1 / 1 |
| `run30` (the picked floor) | 47 / 24 | 19 / 16 (7 / 4) | 26 / 16 (11 / 1) | [0.079, 0.332] | 2 / 1 |
| `verbatim` | 19 / 7 | 7 / 7 (3 / 3) | 15 / 7 (8 / 0) | [0.177, 0.593] | 1 / 1 |
| `renamed` | 39 / 32 | 15 / 10 (6 / 1) | 15 / 10 (6 / 1) | [0.001, 0.251] | 1 / 0 |

On renamed proofs the two told arms are the same calls (the Question), so the arms differ only
on the 26 verbatim proofs: allowed `not_similar`, the judge told of a verbatim copy gains 3
worth pairs and loses 3; with `not_similar` ruled out it gains 8 and loses none, and no
not-worth verbatim pair becomes actionable. The slice the picked floor would hand on
(`run30`) passes the same way; the 10 worth spec-F4 drops go from 2 actionable under `p1` to
5, an interval just above 0 on few pairs.

**Call-level verdicts** (291 calls an arm; `told_strict` counts `told`'s calls on renamed
proofs):

| Arm | `extract_shared` | `reuse_existing` | `intentional` | `not_similar` |
|---|---|---|---|---|
| `p1` | 46 | 3 | 159 | 83 |
| `told` | 71 | 3 | 165 | 52 |
| `told_strict` | 93 | 2 | 150 | 46 |

Telling the proof moves calls out of `not_similar` (83 → 52) more than out of `intentional`
(159 → 165 under `told`, 150 under `told_strict`): even told, the judge sets aside about half
the calls as `intentional`, and 28 of the 58 worth pairs stay not actionable under the picked
arm.

## Decision

**S2 passes: `p1` told the proof, with `not_similar` ruled out for a verbatim copy
(`told_strict`).** By the rule written before the run: it makes 30 of the 58 worth pairs
actionable against `p1`'s 17 (14 gained, 1 lost), the paired difference's 95% interval
[0.104, 0.333] lies above 0, and it makes 1 more of the 39 not-worth pairs actionable, at the
bar. The arm with `not_similar` allowed is inconclusive (22 against 17, interval from −0.033).
So the request a later `p4` sends is `told_strict`'s: `p1`'s system text unchanged, the proof
line of the templates hashed above before the units, no ranges asked for a proven pair, and
`not_similar` not allowed for a verbatim proof (the backlog's form, D8). This changes no
setting; the spec, the ADR and the configuration follow in the hash-proof plan's later
sessions.

Limits: the gain is on fragments-real-v1's labels, from one labeller with a partial audit;
the wording was written on 20 development pairs; half the worth copies are still set aside as
`intentional`, so telling the proof helps the judge but does not make it read every proven
copy as worth acting on.
