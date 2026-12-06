# Judge prompt p5: `p4` with no language named, against `p4` on hono pairs

Does naming no language in the judge's system text change its verdicts on TypeScript pairs?
`p5` is `p4` with "pairs of TypeScript code units" read "pairs of code units", the one
change, so that Python pairs are not asked as TypeScript; `src/toki/configs/v3.toml` carries
it. The check that came with toki's Python parser (the record of that work is in
`docs/records/`). On branch `feat/python-parser`, on top of `d1024c5`. The Question, the
Arms, the Dataset snapshot and the Config, with the hashes of the scripts, the prompts and
the pairs, were committed before any judge call; Metrics and Decision are added after it.

## Question

`p2` to `p4` were each measured before a config carried them
([p2](./2026-11-24-judge-prompt-p2.md), [p3](./2026-12-02-judge-prompt-p3.md),
[hash proof](./2026-12-03-judge-prompt-hash-proof.md)). `p5` was written without a run: if
v3 became the default config, every TypeScript repository would be judged with it. This
entry asks whether `p5` judges TypeScript pairs as `p4` does, within the noise between fresh
calls of one prompt. It is not a search for a better prompt: no outcome makes `p5` better
than `p4`; the outcome is **same** or **differs**.

**Pairs.** The labelled hono sweep pair set the `p3` entry froze
([runs/2026-12-02-judge-prompt-p3/hono-set.json](./runs/2026-12-02-judge-prompt-p3/hono-set.json),
SHA-256 below): 27 pairs, both parts, each pair's two units' code held in the set, so no
embedding model and no index is needed. Strata: held-out right 5, held-out wrong 10,
development right 6, development wrong 3, development near 3. `p5` was not drafted from any
pair, so the set's development part, whose reasoning was read for `p3`, is judged too.
The phase-1 pairs `prompt_check` draws without a set are not used: they need the judged data
directories of the S18b runs, which a field added to `Config` since has left behind
(`experiments/README.md`, "Judge prompt").

**Rule**, stated before the run. Each prompt judges each pair 3 times (`CALLS`), the two
prompts interleaved. A call is **actionable** when it answers `reuse_existing` or
`extract_shared`; a pair is actionable under a prompt when most of its 3 calls are
(`prompt_check.majority`). From `summary.json`:

1. **Agreement within noise.** `agreement.actionable.gap` (the mean, over both prompts, of how
   often one prompt's repeated calls on a pair agree on actionable or not, less how often a
   `p4` call and a `p5` call on that pair agree; averaged over the 27 pairs) is **0.05 or
   less**. Were the two prompts the same, `gap` would be 0 up to noise; 0.05 is about one and
   a third pairs of the 27 turning from full agreement to none.
2. **No unanimous flip.** `agreement.actionable.unanimous_flips` is empty: no pair is
   actionable in all 3 calls under one prompt and in none under the other. Fresh-call noise
   splits a pair's calls; it does not turn all three.
3. **No precision loss beyond one pair.** Of the 13 wrong pairs (held-out and development),
   `p5` makes **at most 1 more** actionable by majority than `p4` (N1).
4. **No recall loss beyond one pair.** Of the 14 right and near pairs (held-out and
   development), `p5` makes **at most 1 fewer** actionable by majority than `p4`.

**Same** when all four hold; **differs** otherwise, and the decision goes to the user (it
decides, with the Python threshold check, whether v3 becomes the default config). A run that
reaches the cap of 400 attempts with calls unanswered writes no summary: the outcome is then
**no result**, raised with the user the same way.

**Reported, not ruled on:** `agreement.verdict` (the same reading on the four verdicts),
per-stratum counts by calls and majority, split pairs, and the summary's `passes`, which is
the `p2` entry's rule (a new prompt must flag more held-out right pairs) and does not apply
to a prompt meant to change nothing. The judge's reasons are read only to describe a pair the
rule flags.

## Arms

`p4` and `p5` (`src/toki/adapters/claude_judge.py`), each judging the same 27 pairs, 3 fresh
calls per pair, interleaved, through `experiments/prompt_check.py --set`
(`experiments/README.md`, "Judge prompt"). The set's pairs carry no hash proof, so neither
prompt adds a proof line: the two requests are the same text and only the system text
differs. Changed for it: `prompt_check.summarise` gives two prompts' `agreement` (rules 1 and
2 above).

```bash
uv run python -m experiments.prompt_check experiments/logs/runs/2026-12-07-judge-prompt-p5 \
    --set experiments/logs/runs/2026-12-02-judge-prompt-p3/hono-set.json --prompts p4,p5
```

162 calls (27 pairs x 2 prompts x 3), one `claude` process at a time; a failed call is asked
again within the cap of 400, and a failure naming a usage or rate limit stops the run, which
the same command resumes from `calls.json`. The scripts, the prompts and the pairs were frozen
before the first call (SHA-256); they are checked by hand before it, and the run does not
start if any differs:

| File | SHA-256 |
|---|---|
| `experiments/prompt_check.py` | `2aa303be925ea3b5bc2fc437c45e4c3b80bcb5973d7901655f92548860fd2cec` |
| `experiments/prompt_set.py` (`unit_from`, imported at run time) | `193c10ec43be2609fcf4ae6ee2ddf0af9194f0287e20599c9dac5f6160b4fe06` |
| `src/toki/adapters/claude_judge.py` (both prompts) | `ab8748b76f4f03645e4bac239537351771a70df61e57d0e827667681091ab571` |
| `src/toki/adapters/claude_cli_judge.py` | `78505f144008c664464dfe7546d8bf4c8197de6e51a3c06379be9d9e801a1de1` |
| `src/toki/adapters/claude_cli.py` | `001fa288d9afc8d5af579d8e5632294aa4ed65feba2e007ed1205f80ebb5622a` |
| `src/toki/configs/v1.toml` (the script's model and effort) | `6707fab0ed0998da83b1d7239d89be15fc9f5b915b11edc789484ac379d7478b` |
| `src/toki/configs/v2.toml` (the same model and effort) | `5719d2f9501815ac1ce6dac291114073e129ec1686d6f4ec2227f9519d56c66e` |
| `p4`, `system_prompt("p4")` (`p1`'s text) | `c91195d0a55a4e08a1ba9eb065a904e7b4f0fde8759322d2b7b4c3a4473607ad` |
| `p5`, `system_prompt("p5")` | `eba6fc7faaceb31b035392656c4ca3aa5e0312c4fc0440f167da72308a6592f6` |
| `experiments/logs/runs/2026-12-02-judge-prompt-p3/hono-set.json` | `7ffded0f25e6a12a9fb2d81fda95ea0962c4f758d897891a18739d6b6c0a6fd5` |

## Dataset snapshot

Hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`), public; the pair set as frozen
for the `p3` entry (its Dataset snapshot says how it was built), unchanged.

## Config

`prompt_check` judges with `src/toki/configs/v1.toml`'s model and effort and the prompt
replaced; v2, the config the commands run, has the same (`claude-sonnet-5-5`, effort
`medium`), so the arms are v2's judge under `p4` and under `p5`. The pipeline's verdict set,
ranges asked for, the CLI judge (`claude` 2.1.337 when written), one process per call, no
internal retry. `run.json` records `v1`, the file the script reads. Unlike a v2 check, no pair
is told a proof (the set has none) and every pair is asked for ranges; neither differs between
the arms. Output (`run.json`, `pairs.json`, `calls.json`, `summary.json`) in
`runs/2026-12-07-judge-prompt-p5/`.

## Metrics

One run of 2026-12-07, 00:43–00:57 NZDT (14 minutes), after the pre-registration commit
`62c355d`: 162 attempts for 162 calls, none failed, none asked again, no usage limit. The
frozen files matched the hashes above after the run. Outputs in
[runs/2026-12-07-judge-prompt-p5/](./runs/2026-12-07-judge-prompt-p5/): `run.json`,
`pairs.json`, `calls.json` (every call; SHA-256
`b3603278b199e6946c0ced4e71c5185a5f59a4dddb05708f4dabaea59eba6479`), `summary.json`
(`d850a6e1269044cd1c19545c23dd5990285d02ad5e587e5f38de7778868b1464`).

**The rule.** The outcome is **differs**, on rule 2 alone:

| Rule | Bar | Reading | Holds |
|---|---|---|---|
| 1. Agreement within noise | `gap` ≤ 0.05 | 0.016 (within: `p4` 0.877, `p5` 0.901; cross 0.872) | yes |
| 2. No unanimous flip | none | **`development_wrong-02`** | **no** |
| 3. Wrong pairs actionable, `p5` less `p4` | ≤ +1 | +1 (4 of 13 against 3) | yes, at the bar |
| 4. Right and near pairs actionable, `p5` less `p4` | ≥ −1 | −1 (6 of 14 against 7) | yes, at the bar |

**By stratum** (actionable calls; pairs actionable by majority):

| Stratum | Pairs | `p4` calls | `p5` calls | `p4` majority | `p5` majority |
|---|---|---|---|---|---|
| held-out right | 5 | 13 of 15 | 13 of 15 | 4 | 4 |
| held-out wrong | 10 | 5 of 30 | 6 of 30 | 2 | 2 |
| development right | 6 | 1 of 18 | 0 of 18 | 0 | 0 |
| development wrong | 3 | 2 of 9 | 5 of 9 | 1 | 2 |
| development near | 3 | 8 of 9 | 6 of 9 | 3 | 2 |
| all | 27 | 29 of 81 | 30 of 81 | 10 | 10 |

Five pairs' calls differ between the prompts; two change their majority:

- **`development_wrong-02`**, the unanimous flip: a verbatim 4-line `while` block of
  `readWebStream` in `src/adapter/aws-lambda/handler.ts` against the same block in
  `adapters/aws-lambda/src/handler.ts`, labelled not worth (a near-copies pair from the hono
  sweep rerun; the sweep audit found such adapter copies not worth acting on). `p4`:
  `intentional` 3 of 3; `p5`: `reuse_existing`, `extract_shared`, `reuse_existing`. Read as the
  rule allows for a pair it flags, the reasons describe the same thing under both prompts: a
  trivial loop in what looks like two copies of the same Lambda adapter, packages unknown.
  Under `p4` each call then calls the loop too small or idiomatic to extract; under `p5` each
  says the whole function around it is probably duplicated and acts on that.
- `development_near-01` (a near pair of `mount`'s branches): `p4` 2 of 3 actionable, `p5` 1 of
  3, so it leaves the majority: rule 4's −1.

The other three keep their majority: `development_near-03` (3 against 2 of 3),
`development_right-01` (1 against 0), `held_out_wrong-09` (2 against 3).

**Reported, not ruled on.** On the four verdicts: `gap` −0.006 (within: `p4` 0.827, `p5`
0.840; cross 0.840), no unanimous flip. Call-level verdicts, `p4` / `p5`: `extract_shared`
18 / 18, `reuse_existing` 11 / 12, `intentional` 31 / 30, `not_similar` 21 / 21. The summary's
`passes` (the `p2` entry's rule) is false on both readings; it does not apply here.

## Decision

**Differs.** By the rule written before the run, `p5` is not shown to judge TypeScript pairs as
`p4` does: rules 1, 3 and 4 hold (3 and 4 exactly at their bars), and rule 2 fails on one
pair, `development_wrong-02`, a pair labelled not worth that `p4` sets aside on all 3 calls and
`p5` calls actionable on all 3. As the rule says, the decision goes to the user: with the
Python threshold check ([entry](./2026-12-07-phase1-python-thresholds.md)), whether v3 becomes
the default config. No setting changes: `src/toki/configs/v3.toml` keeps `p5`, and is still no
command's default; its comment now cites this entry and its outcome.

What the rule could not see: whether one word of the system text caused the flip, or fresh
calls did. Rule 2 assumed noise does not turn all three calls, and on the whole set the
prompts agree as often as each agrees with itself (actionable `gap` 0.016, verdict `gap`
−0.006); but 3 calls on 27 pairs cannot tell a one-pair effect from chance. The flip goes
toward precision loss (a not-worth pair made actionable), the side N1 weighs first.
`docs/backlog.md` has the re-check on more pairs.
