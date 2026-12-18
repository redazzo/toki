# Evidence and limits

This page summarises what has been measured about toki, what it costs to use, and where it
falls short, so that you know what to expect before you adopt it. The figures come from the
[toki white paper](https://redazzo.github.io/toki/white-paper.html) (Sections 6, 7 and 9),
which gives the sources and the full account.

## What has been measured

Every setting in the default configuration, `v6`, was chosen by a logged experiment with a
decision rule fixed before the run, or is recorded as untested.

- **The copies that matter had drifted.** In each of the four public repositories on which
  toki was tried (hono, redis-py, TanStack Query and toki itself), a fix had reached one copy
  late or not at all, and toki paired that copy with its twin. In one private repository, all
  three fixes that a sweep led to were copies of this kind.
- **The agent consolidated more often with the findings.** On cases from hono and redis-py
  history, sessions with toki matched the consolidations that maintainers later made in 4 of
  8 runs, against 2 of 8 without.
- **Any higher cut loses real copies.** On 1,124 distinct pairs from saved runs on four
  repositories, every pair lay at or above 0.70, so a cut there loses none by construction;
  a cut of 0.71 already lost two real copies, and 0.75 lost seven.
- **Every sweep copy group was right.** In a sample of 100 sweep groups, judged by a panel of
  agents rather than by a person, all 17 copy groups were right, as were 62 of the 100 groups
  overall, and 10 more partly so.
- **A check is fast once indexed.** With the index built, a check took 5 to 11 seconds in
  use. Building the index from scratch took 33 to 107 seconds on hono and redis-py.

## What it costs

- **Reading.** Every pair above the cut is shown, and about four in five cosine findings were
  not copies. A session reads between 1 and 38 findings, and a sweep of a large repository
  lists hundreds of groups.
- **Agent time and usage.** In one trial, sessions with toki cost 61% more and took 2.5 times
  as long as sessions without it. The cost lies in the agent's reading of the findings, not in
  the check itself.

## Limits you will meet

- **Two languages.** toki parses TypeScript and Python only.
- **Drift is not stated.** A finding does not say whether one side has changed without the
  other; the agent must read each side's history, and a history cut short by a moved file or a
  shallow clone shows nothing either way.
- **Small, distant or untouched copies are missed.** A function of fewer than four statements
  has no run to prove, a re-write below a cosine of 0.70 is not found by search, and a copied
  block inside a changed function is not searched when the change lies outside the block.
- **The sweep's order does not follow importance.** Groups are ranked by size and cosine, so
  drifted copies can lie hundreds of positions down.
- **A kept pair is shown again.** Nothing yet writes the suppression list, so a pair you
  decided to keep reappears on every check that touches it.
- **Match lines can refer to the working tree.** When a match is itself new code, its lines
  are those of the working tree, and the text output does not say so.
- **The agent can be wrong.** In one trial session the agent shared a sync and async pair
  that the repository deliberately keeps mirrored. In the session on a private repository, the
  agent decided every finding but did not list them for the user, contrary to its
  instructions. Read the agent's report, and answer each finding.

## How strong the evidence is

The evidence is limited: a handful of repositories, one step or one run per question, so that
each difference between arms is a lead rather than proof, and no audited sample of the agent's
decisions yet. The four public trials that found drifted copies ran an earlier build; the
current sweep, re-run on two of them, listed both. That is why toki is report-only: nothing in it marks a finding as safe for an
agent to act on unaided, and the agent changes nothing without your approval. The answers you
record with `toki answer` are what will measure it.
