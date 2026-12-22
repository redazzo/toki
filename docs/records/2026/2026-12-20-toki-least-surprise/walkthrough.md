---
kind: record
date: 2026-12-20
status: current
---

# A walk-through of toki as a newcomer (S11, A13)

Kept as written at S11, from the effort's working folder, trimmed; the
[record](./README.md) says what came after, and [messages.md](./messages.md) is the message
list it was read against. Every line of code in it was written for the walk-through, in a
throwaway repository outside this working tree (ADR-0034, decisions 8 and 9).

Run on 2026-12-20 with this checkout's toki (0.9.0 plus S1–S10's uncommitted work), as
`.venv/bin/toki`, under `NO_COLOR=1`, both streams kept. Config: the repository's own
(`extends = "v6"`), so the embedding model was Qwen3-Embedding-0.6B on this machine: no
code left it, and no step needed a hosted service.

**Where:** a throwaway repository and its home outside this working tree (ADR-0034,
decision 8): `$W/repo` and `$W/home`, `$W` being
a folder under the system's temporary directory. Every line of code below was
written for the walk-through: a small shop in `src/shop/` (Python: `pricing.py`,
`stock.py`, later `basket.py`) and `web/src/format.ts` (TypeScript). `main` holds
`invoice_lines`, `order_total`, `truncateWords` and others; the branch `basket` adds
`receipt_text`, a renamed copy of `invoice_lines`, committed, and `shortenWords`, a renamed
copy of `truncateWords`, uncommitted. A first try copied `order_total` (4 statements):
`toki check: none`, as v6 leaves out functions under 5 statements, so the copy was made
larger.

**The stand-in user.** The rules `toki check` prints say to ask the user whether each
finding is right. The walk-through had no user to ask, so I asked as the rules say and
took the answer "right" from a stand-in, with a plausible reason, recorded below.

The transcript is trimmed: long texts that S10 already read (the section, the skill, the
rules) are cut to their first lines, and repeated output is left out. **✗** marks a line
that failed a rule (the [rules](./README.md#the-rules-toki-is-held-to) 1 to 6), with what was done; everything else read
right. "Fixed" means fixed in this session, in this repository, and the line as it now
reads is given.

## 1. `toki` and the help

```
$ toki
toki finds new code that copies or re-writes code already in a git repository.

Run it inside the repository (or name one with -C PATH):
  toki check         check the work on your branch, committed or not, against the main
                     branch
  ...
Low-level:
  toki index         build the index of one commit (check and sweep build it when needed)
  ...
The first check makes an index of the commit your work is compared with (every function and
block in it), which takes a few minutes; later checks reuse it. ...
```

- **✗ rule 2** (one word for each thing): the start guide says an index is *made*, the
  next line that it is *built*; the **Terms** avoid "build". The same in `index --help`
  ("Build the index of one commit", `--rebuild`: "build anew"), `sweep --help` ("Builds the
  commit's index"), every `--wait` help ("while another toki builds or prunes"), the line a
  new index prints (`toki check: building an index of the main branch, which can take a few
  minutes`), `check`'s failure wording ("finding or building the index"), `index`'s
  "--rebuild builds it again" and the no-index message ("build one with `toki index`").
  **Fixed:** "make" in each (`toki index  make the index of one commit (check and sweep
  make it when needed)`; `toki check: making an index of the main branch, …`; "--rebuild
  makes it again"; "make one with `toki index --rev …`"). The option `--rebuild` keeps its
  name. The avoided-words test now catches "build(s/ing) an/the/its index", "builds it",
  "build anew".
- **✗ rule 2**: `toki --help` listed `setup` as "write the repository's toki config and
  coding-session instructions"; **Terms**: "the section", not "the instructions".
  **Fixed:** "write the repository's toki config and the toki section, each after a yes".
- Each `COMMAND --help` was read whole (`19-help.txt`): what each does, its real defaults,
  `--wait` in seconds, `-C` and other paths, the exit codes and the home said once there. No
  other line failed.

## 2. `toki setup`

No terminal, no `--yes`:

```
$ toki setup --home $W/home < /dev/null
toki setup: wrote nothing, as no one could be asked; run `toki setup --yes` to write what is shown below, or run `toki setup` on a terminal to be asked
  main branch:    main
  source folders: src
  .toki/config.toml: would be created
      # toki's settings for this repository, on top of the shipped config it extends;
      ...
  CLAUDE.md: would be created
      ## Duplicate check (toki)
      ...
  .claude/skills/toki-check/SKILL.md: would be created
      ...
toki status: ready; toki check and toki sweep can run here
  ...
[exit 0]
```

On a terminal, typed answers (`maybe`, `y`, `3`, then `1`; then `n` to each file):

```
toki setup can put a short section in CLAUDE.md or AGENTS.md that makes coding sessions run toki check; it shows the section and asks before it writes.
Which file gets it? [1 CLAUDE.md, 2 AGENTS.md, N neither] maybe
toki setup: answer 1 for CLAUDE.md, 2 for AGENTS.md, or n for neither (a blank answer is n)
Which file gets it? [1 CLAUDE.md, 2 AGENTS.md, N neither] y
toki setup: answer 1 for CLAUDE.md, 2 for AGENTS.md, or n for neither (a blank answer is n)
Which file gets it? [1 CLAUDE.md, 2 AGENTS.md, N neither] 3
toki setup: answer 1 for CLAUDE.md, 2 for AGENTS.md, or n for neither (a blank answer is n)
Which file gets it? [1 CLAUDE.md, 2 AGENTS.md, N neither] 1
toki setup would create .toki/config.toml with:
    ...
Create .toki/config.toml? [y/N] n
toki setup would create CLAUDE.md with:
    ...
Create CLAUDE.md? [y/N] n
toki setup would create .claude/skills/toki-check/SKILL.md with:
    ...
Create .claude/skills/toki-check/SKILL.md? [y/N] n
toki setup: wrote nothing, as you said no
  main branch:    main
  source folders: src
  .toki/config.toml: not created, as you said no
  CLAUDE.md: not created, as you said no
  .claude/skills/toki-check/SKILL.md: not created, as you said no
```

Again, `2` for `AGENTS.md`, and `sure` to a yes-or-no question:

```
Create .toki/config.toml? [y/N] sure
toki setup: answer y or n (a blank answer is n)
Create .toki/config.toml? [y/N] n
...
  .claude/skills/toki-check/SKILL.md: not offered, as the toki section goes in AGENTS.md, and the skill is for the coding sessions that read CLAUDE.md
```

With `--yes`, then a second time, then `--json`:

```
$ toki setup --yes --home $W/home
toki setup: wrote .toki/config.toml, CLAUDE.md and .claude/skills/toki-check/SKILL.md
  ...
  next: commit .toki/config.toml, CLAUDE.md and .claude/skills/toki-check/SKILL.md, so every clone of the repository has them; then `toki check` checks the work on your branch

$ toki setup --home $W/home --yes
toki setup: nothing to write; this repository is set up
  main branch:    main
  source folders: src
  .toki/config.toml: kept as it is; the checks below read it
  CLAUDE.md: already holds the current toki section
  .claude/skills/toki-check/SKILL.md: already the current one

$ toki setup --json --home $W/home
{ "status": "ok", ..., "files": [{"path": ".toki/config.toml", "action": "kept", ...}, ...],
  "left_out": [], "not_applied": [], "next": null, "checks": {...} }
```

The S8 `open` row, judged here: a `--main` that names no branch, in a clone with no
`.toki/config.toml`:

```
$ toki setup --main nosuch --yes --home $W/home          (before)
toki setup: wrote .toki/config.toml, CLAUDE.md and .claude/skills/toki-check/SKILL.md
  main branch:    not found; no main branch 'nosuch', locally or on origin; name this repository's main branch with --main, or save it as `main` under [repository] in .toki/config.toml
  ...
  next: commit .toki/config.toml, ...
```

- **✗ rules 3 and 4**: the typo was saved as `main = "nosuch"`, and the step it gives
  ("name … with --main") does not work: a later `toki setup --main main` keeps the config
  and does not apply `--main`. **Fixed:** refused before any question, nothing written:

```
$ toki setup --main nosuch --home $W/home
toki setup: no branch 'nosuch', locally or on origin, so it wrote nothing; give --main a branch that exists, or leave --main out to find the main branch
[exit 2]
```

  In a repository with no commit yet (no branch at all), `--main` is taken as before.
  `tests/test_setup.py`, `test_a_main_naming_no_branch_writes_nothing_and_exits_2`.

## 3. `toki status`

```
$ toki status --home $W/home
toki status: ready; toki check and toki sweep can run here
  repository:      $W/repo, branch basket at 1c18872d9418
  main branch:     main; your work is compared with c838d20b496e
  config:          v6, from the repository's .toki/config.toml
  home:            $W/home/repo-8d66f603, not made yet; the first check makes it
  index:           none made yet; the first check makes one, which takes a few minutes
  embedding model: Qwen/Qwen3-Embedding-0.6B, downloaded
  source folders:  src: 5 of the 8 files at HEAD are under them, 5 of them in a language toki reads
[exit 0]
```

## 4. `toki check`, and its rules followed to the letter (A11)

```
$ toki check --home $W/home
toki check: building an index of the main branch, which can take a few minutes      (now: making)
toki check: 2 findings
  compared with bd6a511926d8, where your branch left main, under config v6

f-f1679478d62d9722  proof, cosine 0.629 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/shop/basket.py:4-21 receipt_text (all lines new)
  match: src/shop/pricing.py:34-51 invoice_lines
  lines: new 8-12 = match 38-42
  lines: new 13-21 = match 43-51
  proof: the largest matched run is a copy with identifiers or literals changed

f-974753c3e99c4154  proof
  new:   web/src/format.ts:24-30 shortenWords (all lines new)
  match: web/src/format.ts:16-22 truncateWords
  lines: new 25-29 = match 17-21
  proof: the largest matched run is a copy with identifiers or literals changed

Run saved in $W/home/repo-8d66f603/runs/20261220T080109.512302-dc686d08-slm91313 (answers.json, findings.json, run.json, snapshot.patch)

**Decide each finding `toki check` prints.** The `compared with` line, ...
... (the rules, as S10 left them) ...
[exit 0]
```

It found the committed copy and the uncommitted one, and named the main branch.

- **✗ A11** (the rules name a line the tool does not print as it prints it): the rules said
  each finding starts with "`proof`, or `cosine <score> (<model>)`"; the first one starts
  with both. **Fixed** in `src/toki/deciding.md`: "`proof`, `cosine <score> (<model>)`, how
  alike that embedding model finds the two (at most 1), or both".

**Following the rules.** Each step, as the rules say it:

1. *The `compared with` line names the commit*: `bd6a511926d8`, where `basket` left `main`.
2. *Run `git log -L <start>,<end>:<file> <base>` on each side … skip a side marked `(all
   lines new)`*: both new sides are `(all lines new)`, so skipped. The match sides have no
   `(base …)`, so their printed lines are their lines in that commit:
   `git log -L 34,51:src/shop/pricing.py bd6a511926d8` and
   `git log -L 16,22:web/src/format.ts bd6a511926d8`. Each history is the one commit that
   added the whole range, so, as the rules say, drift is "not verified".
   `git rev-parse --is-shallow-repository`: `false`.
3. *Do the two sides do the same job?* `receipt_text` and `invoice_lines` format order
   lines with the same column widths and round the tax the same way before the total;
   `shortenWords` and `truncateWords` are the same steps line for line.
4. *Recommend reuse or extract only when (1) and (2) hold*: (1) changing the widths or the
   rounding in one and not the other makes receipts and invoices disagree; changing the
   split or the ellipsis in one shortens text two ways. (2) `basket.py` can import from
   `shop.pricing`; `shortenWords` is in the same file as `truncateWords`.
5. *Record your decision as soon as you make it*, with the check's `--home`:

```
$ toki answer f-f1679478d62d9722 --agent --decision extract --evidence "src/shop/basket.py:4-21 and src/shop/pricing.py:34-51 apply one formatting rule (...); basket.py can import from shop.pricing, so extract a format_lines(order, rate, labels) there. Drift not verified: git log -L shows only the commit that added invoice_lines." --home $W/home
toki answer: recorded the agent's answer to f-f1679478d62d9722
  decision: extract
  evidence: src/shop/basket.py:4-21 and ...
Saved in $W/home/repo-8d66f603/runs/20261220T080109.512302-dc686d08-slm91313/answers.json

$ toki answer f-9747 --agent --decision reuse --evidence "web/src/format.ts:24-30 shortenWords does what truncateWords (16-22) does, line for line; ... same file, so shortenWords can call truncateWords. Drift not verified: ..." --home $W/home
toki answer: recorded the agent's answer to f-974753c3e99c4154
  ...
```

6. *Report, ask, and record the user's answer … in their words.* What I would ask: "toki
   found two copies on `basket`. f-f1679478: `receipt_text` (src/shop/basket.py:4-21) is
   `invoice_lines` (src/shop/pricing.py:34-51) with names changed; I recommend extracting
   one formatter both call. f-9747: `shortenWords` (web/src/format.ts:24-30) is
   `truncateWords` (16-22); I recommend calling it. Is each a real copy (right or wrong)?
   Should I make either change?" The stand-in's answers: f-f1679478 "right: yes, I copied
   invoice_lines for the receipt; leave it for now", later "it led to the change"; f-9747
   "right, a straight copy of truncateWords; reuse it". No change was made to the
   walk-through's code (none was asked of the walk-through).

## 5. `toki answer`

> **Since this walk-through** (commit `eb4f589`, after S12), the user's answer is `copy` or
> `not-copy`, and the question in step 6 above is "is each a real copy or re-write?":
> "right or wrong" was read as "is the agent right?". `right` and `wrong` are still taken.
> The output below is as it was run then; today the field reads `a real copy: yes`, the
> failures say "a real copy (copy or not-copy)" and "the findings not yet answered", and
> `history` prints `answered by a person: 1, real copies: 1`. [messages.md](./messages.md)
> has the text as it now stands.

```
$ toki answer f-f1679478 right --no-change --note "yes, I copied invoice_lines for the receipt; leave it for now" --home $W/home
toki answer: recorded the user's answer to f-f1679478d62d9722
  right: yes
  led to a change: no
  planted as a test: not answered
  decision: not answered
  note: yes, I copied invoice_lines for the receipt; leave it for now
Saved in .../answers.json; `toki history` counts it under config v6

$ toki answer f-f1679478 right --changed --home $W/home
toki answer: recorded the user's answer to f-f1679478d62d9722, changing what an earlier answer said
  right: yes
  led to a change: yes (was no)
  ...

$ toki answer f-0000 right --home $W/home
toki answer: no saved run of this repository showed a finding 'f-0000'; give the id `toki check` printed (`toki history` lists the findings not yet read)
[exit 1]
$ toki answer f-f1679478 --home $W/home
toki answer: say whether the finding is right or wrong, as the user answered it; `toki answer --help` shows both forms
[exit 2]
$ toki answer f-f1679478 right --agent --home $W/home
toki answer: --agent records the agent's answer, which takes no right or wrong; `toki answer --help` shows both forms
[exit 2]
$ toki answer f-f1679478 --evidence x --home $W/home
toki answer: --evidence records the agent's answer: add --agent; `toki answer --help` shows both forms
[exit 2]
$ toki answer f-f1679478 right --run nosuchrun --home $W/home
toki answer: this repository has no saved run 'nosuchrun' in $W/home/repo-8d66f603/runs; leave out --run to answer in the latest run that showed the finding
[exit 1]
$ toki answer f- right --home $W/home
toki answer: 'f-' starts the ids of 2 findings (f-974753c3e99c4154, f-f1679478d62d9722); give more of the id
[exit 1]
$ toki answer --json f-0000 wrong --home $W/home
toki answer: no saved run of this repository showed a finding 'f-0000'; ...       (stderr)
{ "status": "failed", "error": "toki answer: no saved run of this repository showed a finding 'f-0000'; ..." }
[exit 1]
```

To see its output, `toki answer f-9747 right --planted` was also run, with `--json` and
without (`--planted` cannot be undone: D10, known):

```
Saved in .../answers.json; `toki history` leaves it out of its counts, as planted as a test
```

- **✗ rule 2** (reads wrong): "as planted as a test". **Fixed:** "…, as a copy planted as a
  test".

## 6. `toki history`

```
$ toki history --home $W/home
toki history: config v6, saved runs in $W/home/repo-8d66f603/runs
  runs: 2 (0 failed, 0 unfinished, 0 with no function to check)
  branches: 1 (with a run that checked a function; 0 more showed only findings planted as tests, left out)
  findings shown: 1 (1 more planted as tests, left out)
  read by a person: 1, right: 1
  led to an approved change: 1

$ toki history --config v5 --home $W/home
toki history: warning: shipped config v5 sets alignment_threshold, ..., which toki no longer uses: it ignores them, and nothing needs doing
toki history: config v5, saved runs in ...
  ...
  other configs, not counted: v6 (2 runs); to count one, name it with --config, or a file that extends it and sets the same
```

## 7. `toki sweep` and `toki index`

```
$ toki sweep --home $W/home
toki sweep: building an index of HEAD, which can take a few minutes      (now: making)
toki sweep: 2 groups of copies to look at in 6828a1ce3729
  under config v6, cosines from Qwen/Qwen3-Embedding-0.6B

g-copies-f1679478d62d9722  2 functions (copies), best cosine 0.629
  src/shop/basket.py:4-21 receipt_text
  src/shop/pricing.py:34-51 invoice_lines

g-near_copies-61a6404f721c5b36  2 blocks (near copies), best cosine 0.866
  src/shop/pricing.py:38-46 invoice_lines.for@1
  src/shop/pricing.py:15-18 order_total.for@1

$ toki sweep --home $W/home --out $W/sweep.md
...
Report written to $W/sweep.md

$ toki index --home $W/home
toki index: 6828a1ce3729 is already indexed (6 functions and 6 blocks); --rebuild builds it again      (now: makes)
$ toki index --rev nosuch --home $W/home
toki index: no commit named 'nosuch' in this repository: give a branch, tag or commit that exists (`git log --oneline` lists them)
[exit 1]
$ toki index --json --rev HEAD --home $W/home
{ "status": "ok", "commit": "6828a1ce…", "reused": true, ... }
```

On a terminal, `toki index --rebuild --rev main`:

```
toki index: building an index of main, which can take a few minutes      (now: making)
toki index: loading the embedding model (the first run downloads it)
toki index: parsing files 4 of 4
toki index: indexed bd6a511926d8: 5 functions and 5 blocks from 4 files in 0 s
```

- The sweep reports `HEAD`; the uncommitted `shortenWords` is not in it, and nothing says
  so. Not a failed line (the help and the outcome line both say it sweeps one commit), but
  a newcomer may be surprised: **F62**, `open` for S12's backlog.

## 8. The failures

**Outside a repository**, and **a `-C` that does not exist** (`15-no-repo.txt`): each
command says `<path> is not in a git working tree: run toki inside a repository, or name
one with -C PATH`, or `there is no directory <path>: name a repository with -C PATH`; exit
2 for all but `check`, which fails open (exit 0), and `--json` gives `bad_command_line`
with `error`. `toki instructions --home x` is refused (`instructions` takes no `--home`).

**A bad config key and value** (`16-bad-config.txt`):

```
$ toki sweep --home $W/home
toki sweep: bad config: $W/repo/.toki/config.toml: unknown config keys: top_kk; did you mean top_k for top_kk?; fix it, or name another with --config
[exit 2]
$ toki check --home $W/home
toki check: failed while reading the config, so your work was not checked
  $W/repo/.toki/config.toml: source_roots: expected a list of text, got the text "src"; fix it, or name another with --config
  The check only reports, so carry on with your work.
$ toki history --home $W/home
toki history: bad config: ...: time_budget_s: expected a number, got the text "ten"; fix it, or name another with --config
$ toki setup --config v99 --home $W/home
toki setup: bad config: no shipped config named 'v99'; shipped: v0, v1, v2, v3, v4, v5, v6; name one of them with --config, or leave it out
```

**A home that cannot be written** (`$W/rohome`, mode 555; restored after):

```
$ toki status --home $W/rohome          (before)
toki status: ready; toki check and toki sweep can run here
  ...
  home:            $W/rohome/repo-8d66f603, not made yet; the first check makes it
$ toki check --home $W/rohome
toki check: failed, so your work was not checked
  cannot use $W/rohome/repo-8d66f603: permission denied; check that you can read and write it, then run it again
  The check only reports, so carry on with your work.
$ toki index --home $W/rohome
toki index: cannot use $W/rohome/repo-8d66f603: permission denied; check that you can read and write it, then run it again
[exit 1]
```

- **✗ rule 3** (what toki suggests works): `status` said "ready" and "the first check makes
  it", and the first check could not. **Fixed:** a problem when the home, or the nearest of
  its parents that exists, cannot be written (`home.unwritable`):

```
$ toki status --home $W/rohome
toki status: 1 problem to fix first, each with its fix below
  ...
  home:            $W/rohome/repo-8d66f603, not made yet
                   problem: $W/rohome cannot be written, so a check cannot save its index or
                   runs there; make it writable, or name another home with --home or TOKI_HOME
```

A run folder that cannot be written (`toki answer` into it):

```
toki answer: cannot use $W/home/repo-8d66f603/runs/20261220T080109.512302-dc686d08-slm91313/.answers.json.gveevyty.tmp: permission denied; ...      (before)
toki answer: cannot use $W/home/repo-8d66f603/runs/20261220T080109.512302-dc686d08-slm91313/answers.json: permission denied; check that you can read and write it, then run it again
```

- **✗ rule 2**: it named the temporary file beside `answers.json`, which no one sees.
  **Fixed** in `files._write_whole`, so every file toki writes whole (answers, runs,
  `sweep --out`, `setup`'s files) is named as asked for.

**An unreadable saved run** (`run.json` cut off, then mode 000; `answers.json` not as
`check` wrote it):

```
$ toki history --home $W/home
toki history: config v6, saved runs in ...
  ...
  other configs, not counted: no readable config (3 runs); to count one, name it with --config, or a file that extends it and sets the same      (before)
  skipped: 1 run that cannot be read (left by an older toki, or damaged), first 20261220T080239…: run.json is missing or is not a JSON object; nothing counts them, so fix each by hand or delete its folder      (before)
  warning: cannot read 20261220T080109…/answers.json (entry 1 of its findings has no finding_id or no user answer), so its answers are not counted; fix it by hand, in the shape `toki check` wrote it
$ toki answer f-9747 right --home $W/home
toki answer: cannot read .../answers.json (entry 1 of its findings has no finding_id or no user answer), so `toki history` does not count its answers either and a finding that run showed cannot be answered; fix the file by hand, in the shape `toki check` wrote it, or answer in another run with --run
[exit 1]
```

- **✗ rule 3**: the runs whose config could not be read (the bad-config checks above) were
  listed as a config, with "to count one, name it with --config", which no `--config` can
  do. **Fixed:** their own line: `not counted: 4 runs whose config could not be read, which
  no config counts`.
- **✗ rule 1** (says what happened): a `run.json` this user cannot read was "missing or is
  not a JSON object". **Fixed:** "run.json is missing, cannot be read or is not a JSON
  object".

**An option the command does not take** (`20-bad-options.txt`):

```
$ toki --wait 5 status
usage: toki status [-h] [-C PATH] [--home DIR] [--config CONFIG] [--main BRANCH] [--json]
toki status: error: unrecognized arguments: --wait
[exit 2]
$ toki history --wait 5          (before)
usage: toki [-h] [--version] [-C PATH] [--home DIR] [--config CONFIG] [--main BRANCH]
            [--wait SECONDS] [--json]
            COMMAND ...
toki: error: unrecognized arguments: --wait 5
[exit 2]
```

- **✗ rules 3 and 5**: given after the command, the refusal showed toki's own usage, which
  lists the very `--wait` it refused, and said `toki:`; given before it, the command's
  usage and `toki status:`. **Fixed** (`cli._parse`): the command's parser refuses it,
  either side:

```
$ toki history --wait 5
usage: toki history [-h] [-C PATH] [--home DIR] [--config CONFIG] [--json]
toki history: error: unrecognized arguments: --wait 5
[exit 2]
```

  The upgrading guide's heading is now `"toki <command>: error: unrecognized arguments: …"`.

**Ctrl-C during an index build** (`kill -INT` to the `toki index --rebuild --rev main` I
started, 2 s in):

```
toki index: building an index of main, which can take a few minutes      (now: making)
toki index: stopped
[exit 130]
```

With `--json`: the same line, then `{"status": "stopped", "error": "toki index: stopped"}`,
exit 130. The index made before stayed (`toki index --rev main`: already indexed).

## 9. Lines found while writing the message list

Reading every message for `messages-final.md` found three more lines with an avoided word,
each fixed:

- `HEAD and <branch> share no commit, so there is no base to check your work against` →
  "… so there is no commit to compare your work with" (and the guide's heading).
- `toki check: --commits A..B names its own base; leave out --main, or --commits` →
  "--commits A..B compares B with A, not with the main branch; leave out --main, or
  --commits".
- The store of another schema: "Deleting it loses its cached vectors, transforms, event log
  and index builds; later runs rebuild the index" → "Deleting it loses what it saved, the
  code it embedded and the records of its indexes and runs; later runs make the index
  again".

## Not failed, noted

- `toki answer` with no such finding, no such run or an id that starts two ids exits 1, not
  2: the command line is valid and the answer is about the saved runs (ADR-0039, decision 5).
- `check --json`'s `error` has no `toki check:` in front, where other commands' have their
  name: D5 made it the text of `failure.message`.
- `indexed … in 0 s` for an index whose vectors were all cached: rounded, and true.
- The first-meet docs (README, `site/`, guides) still say an index is *built*: S12 (F59).
