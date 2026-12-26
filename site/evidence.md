# Evidence and limits

Here's what we measured when evaluating toki, what it costs in overhead, and where it falls
short—so you know what to expect before adopting it. Numbers come from the
[toki white paper](https://redazzo.github.io/toki/white-paper.html) (Sections 6, 7, and 9).

## Empirical results

Defaults in `v6` were chosen through logged experiments with pre-registered decision rules
(any untested defaults are explicitly marked in the config).

- **Catches drifted clones.** Across all four public repos evaluated (`hono`, `redis-py`,
  `TanStack Query`, and `toki` itself), toki paired lagging copies where a fix had landed in
  one twin late or not at all. In one private repo, all three fixes from a sweep addressed
  drifted clones.
- **Mixed effect on agent decisions.** On historical cases from `hono` and `redis-py`, agents
  given toki findings matched subsequent maintainer consolidations in 4 of 8 runs, versus
  2 of 8 without. On cases where maintainers deliberately kept two copies, agents given
  findings kept them in 2 of 4 runs, versus 4 of 4 without. In a separate trial of sweep
  reports, sessions with and without the report did equally well.
- **Stricter cutoffs drop real clones.** Across 1,124 distinct pairs from saved runs on four
  repos, every logged pair scored ≥ `0.70`. Raising the cutoff to `0.71` immediately dropped
  2 true clones; `0.75` dropped 7.
- **100% accurate sweep copy groups.** In a 100-group sample audited by a panel of LLM agents
  (not human annotators), all 17 copy groups were accurate, along with 62 of 100 groups
  overall (plus 10 partially accurate).
- **Fast incremental checks.** Once indexed, checks finished in 5–11 seconds. Making an
  index from scratch took 33–107 seconds on `hono` and `redis-py`.

## Overhead

- **Review noise.** Every pair above `0.70` is reported, and roughly 4 in 5 cosine findings
  are not clones. Sessions inspected anywhere from 1 to 38 findings; sweeping a large repo
  can emit hundreds of groups.

## Known limitations

- **Language support:** TypeScript and Python only.
- **No automatic drift detection:** Findings don't tell you if one unit evolved without the
  other. Agents infer drift by running `git log -L` on where each side was in the
  base commit, which is inconclusive after file moves or in shallow clones.
- **Missed clones:** Functions under 4 statements can't produce a hash proof;
  re-implementations scoring below `0.70` aren't retrieved; and duplicated blocks inside a
  modified function aren't checked if your edit didn't touch that block.
- **Hosted models are uncalibrated:** The `0.70` cutoff and every result above were measured
  with `v6`'s local model. No hosted embedding model has been measured, so its findings may
  be noisier or sparser until you tune `embedding_threshold`.
- **Unprioritized sweep rankings:** Sweep groups sort by size and cosine, not drift, so
  important clones can sit hundreds of rows down.
- **Kept pairs resurface:** The suppression list isn't populated automatically yet, so pairs
  marked `keep` reappear whenever a diff touches them.
- **Agents still make mistakes:** In one trial, an agent consolidated a sync/async pair that
  the repo intentionally kept mirrored. In the private deployment, the agent evaluated every
  finding but skipped showing them to the user despite instructions. Review the
  changes it reports as you would any other.

## Strength of the evidence

This evidence is preliminary: small repo set, single-pass experiments, and 1–2 runs per case.
Differences between arms are directional signals, not statistically proven results, and we
haven't yet audited a sample of agent decisions. The four public drift findings came from an
earlier build, though rerunning the current sweep reproduced both tested cases.

toki itself stays report-only and marks nothing as safe to refactor. Your coding agent does act
on its own decisions without asking you, and those decisions have not been audited. If that is
too early for your repo, tell the agent in `CLAUDE.md` or `AGENTS.md`, outside the toki section,
to ask before it changes code because of a finding. (Release 0.10.0 still asks:
[what differs](getting-started.md#5-let-coding-agents-run-checks).)
