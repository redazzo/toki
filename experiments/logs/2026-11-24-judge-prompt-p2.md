# Judge prompt p2: what `intentional` means

Does a prompt that says a verbatim copy in an unrelated unit is not `intentional` turn more
copied-block pairs actionable without losing precision? Run on 2026-11-24 from branch
`feat/fragment-detection`, on top of `089b53a`.

## Question

Backlog, "Verbatim copies judged `intentional`". Everything in this section was written before
the first judge call.

**The prompt.** `p2` (`adapters/claude_judge.py`) differs from `p1` in two places: the
`intentional` line, and the "when in doubt" rule, which now says that a verbatim or
near-verbatim copy of specific logic leaves no doubt. It was drafted from the in-sample
reasonings in `runs/2026-11-23-phase1-thresholds-and-judge/pairs.json` only. The range rules
are `p1`'s. It is not revised after the held-out verdicts.

**Sets.** The held-out set decides; the in-sample set is reported.

- *Held-out*: partial-v1's 70 cases outside `--sample 30 --seed 20261121`. `right`, 20 pairs:
  each case's highest-cosine right pair (every right pair's new unit is planted; the pair
  enters the pool if it holds the whole planted region), drawn at random from that pool with
  seed 20261121. `wrong`, 20 pairs: the highest-cosine wrong pair of each case that has one at
  or above 0.65, the top 40 of those by cosine, then 20 drawn with the same seed. Wrong pairs
  carry no hand label: some may be real duplicates that the ground truth does not list
  (`title`/`title`), so a flag on one is not always an error, under either prompt.
- *In-sample*: S18b's 11 `missed` and 12 `wrong_dismissed` pairs, redrawn from the same
  captured pairs. `p2` was drafted from reasonings on these pairs.

**Rule (D3).** `claude-sonnet-5-5` through the CLI judge, 3 fresh calls per pair and prompt.
`p2` passes if, on the held-out set, more `right` pairs are actionable than under `p1`, and no
more `wrong` pairs are. Two readings, by calls and by pairs with a majority of the 3 calls
actionable; it passes only if both agree that it does. The in-sample counts are reported
beside it and do not decide.

**Cost.** At most 400 calls in all, counting every failed attempt and trial; 63 pairs
of 2 prompts x 3 calls are 378. A failed call is asked again within the cap. If the CLI
reports a usage limit the run stops.

## Arms

`p1` and `p2` (`adapters/claude_judge.py`), each judging the same 63 pairs, 3 fresh calls per
pair, interleaved, through `experiments/prompt_check.py` (`experiments/README.md`, "Judge
prompt"). Nothing else differs.

## Dataset snapshot

hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`);
`experiments/datasets/partial-v1/dataset.json` (100 cases; 70 held out), `reimpl-v1` and
`reimpl-v2` (30 sampled cases each) for the in-sample pairs. Pairs are those search handed
the judge under `experiments/configs/e1-original-none.toml` (no cosine cut), as S18b; the
in-sample pairs came out identical to S18b's `pairs.json` (names and cosines).

## Config

`config/v1.toml` with `prompt_version` replaced: `claude-sonnet-5-5`, effort `medium`, the
pipeline's verdict set, ranges asked for, CLI judge. One `claude` process per call, no
internal retry. 378 calls were made, 0 failed, 0 trials. Output: `pairs.json` (the pairs),
`calls.json` (every call: verdict, confidence, reasoning, ranges) and `summary.json` in
[runs/2026-11-24-judge-prompt-p2/](./runs/2026-11-24-judge-prompt-p2/).

## Metrics

Actionable (`reuse_existing` or `extract_shared`): calls (of 3 per pair) and pairs by majority
of 3. Every actionable call had ranges inside both units, so stage 7's range check drops
none. "Split" is pairs whose 3 verdicts were not all the same, in parentheses those that
split on actionable or not.

| Set | Pairs | p1 calls | p2 calls | p1 pairs | p2 pairs | Split p1 | Split p2 |
|-----|-------|----------|----------|----------|----------|----------|----------|
| held-out right | 20 | 44/60 | 60/60 | 15 | 20 | 8 (5) | 3 (0) |
| held-out wrong | 20 | 9/60 | 13/60 | 3 | 4 | 2 (0) | 5 (1) |
| in-sample `missed` | 11 | 10/33 | 29/33 | 3 | 10 | 3 (3) | 2 (1) |
| in-sample `wrong_dismissed` | 12 | 1/36 | 3/36 | 0 | 1 | 1 (1) | 0 (0) |

- The 3 held-out wrong pairs `p1` flags (`getHeaders`, `createRequest`, `getCookies`, each a
  same-named method in another adapter) are flagged by `p2` in every call too.
- `p2` adds `secureHeaders.for@3` ~ `Node.insert.for@14` (p019, 0/3 to 3/3: part of the
  planted block against a sibling loop of its donor) and one low-confidence call on `endTime` ~
  `startTime` (p018, 1/3). In-sample it adds `sendClientRequest.if@2` ~ `.for@9` (r001, 1/3 to
  3/3).
- `intentional` calls that carry ranges: held-out right 11 under `p1`, 0 under `p2`; held-out
  wrong 3 and 4; `missed` 17 and 2; `wrong_dismissed` 0 and 0. `p2` uses `intentional` far
  less.
- Actionable calls at `high` confidence: 10 under `p1`, 17 under `p2`, all sets together.

## Decision

**`p2` fails.** The rule asks for more `right` pairs actionable, which holds (15 to 20 pairs,
44 to 60 calls), and no more `wrong` pairs, which does not: 3 to 4 pairs and 9 to 13 calls.
Both readings fail. `p2` stays in `claude_judge.py` beside `p1`, in no config; `p1` and
`config/v1.toml` are unchanged; the backlog entry stays open.

The margin is small but not noise on the pair that flips: p019 is 0/3 under `p1` and 3/3
under `p2`. Its new loop and the match are sibling loops of `Node.insert`, so a reader could
call them duplicates, but the new one has an extra condition, which `p2`'s own text says is
not a copy; `p2` did not follow it. r001 (1/3 to 3/3, in-sample) is the same kind of pair. So
`p2` also loosens near-copies, as well as fixing verbatim ones. These readings came after the
verdicts and do not change the outcome: the rule counts unlabelled wrong pairs as they are.
Another prompt needs a fresh held-out set, since this one has now been seen; a ground truth
that lists real duplicates (backlog, "A precision ground truth…") would sharpen the check.
