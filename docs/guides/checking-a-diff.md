---
kind: guide
status: current
updated: 2026-12-28
---

# Check a diff for duplicated code

This guide runs `toki check` on a TypeScript or Python repository: it looks at your work, or at one
commit against another, for code that copies or re-writes code already there, prints the
findings and saves the run. It also records the answers to the findings, counts them, and
sets a repository up so that its coding sessions run the check themselves. What each
command does, prints and exits with is in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy),
and the findings document's fields in its
[findings schema](../reference/diff-check-pipeline.md#findings-schema). This guide gives only
the steps.

## Before you start

- toki [installed as a tool](./installing-toki.md), so that `toki` is on the `PATH`. From a
  checkout of toki instead, run `path/to/toki/.venv/bin/toki` in place of `toki`, after
  `uv sync` in the checkout.
- A git repository of TypeScript or Python, or both. Only `.ts`, `.mts`, `.cts`, `.tsx`,
  `.py` and `.pyi` files are parsed, less the files `exclude_globs` drops (tests, type declarations, generated and vendored
  code).
- A GPU is used when torch sees CUDA; on a CPU the model runs in fp32, more slowly. An index
  is kept per kind of machine, so one made on a GPU is not used on a CPU: the check there
  makes its own.

<a id="check-uncommitted-work-in-one-command"></a>

## Check your work in one command

From anywhere inside the repository (or name it with `-C PATH`), first see what the check
will use:

```bash
cd path/to/repo
toki status
```

Its first line says `ready`, or how many problems to fix first; each problem ends with its
fix. It names the main branch and the commit your work is compared with, the config and
where it comes from, the home, the index, the embedding model and the source
folders. It changes nothing and makes no network or model call. In a repository toki has
not been set up in, run `toki setup` first ([below](#add-the-check-to-a-repository)).

Then check:

```bash
toki check
```

It checks the work on your branch as it stands, committed or not, untracked files included
(ignored files are left out), against the commit where your branch left the main branch
(git's merge base of `HEAD` and the main branch). The main branch is the one
`origin/HEAD` points at, else `main`, else `master`, unless the repository's
`.toki/config.toml` saves another; name another with `--main BRANCH`. The
config is the repository's `.toki/config.toml`, else the shipped `v6` (`v6-cpu` where toki is
installed with the CPU-only torch); `--config` names
another (a shipped config's name or a TOML file,
[configuration](../reference/configuration.md#the-toml-file)).

The first check in a repository makes the index of that commit and says so on stderr
(`toki check: making an index of the main branch, which can take a few minutes`); later
checks of the same commit reuse it, and take under a minute. The check makes no model call
but the embedding model's, which runs on the machine under the shipped configs, so no code
leaves it
([where code leaves the machine](../reference/architecture.md#where-code-can-leave-the-machine));
run it in the background all the same, since making the first index takes minutes. A second
toki run on the same repository waits while one makes the index, up to `--wait` seconds
(2400 by default).

The first line printed says what happened:

- `toki check: none` — no finding.
- `toki check: 2 findings` — then a line `compared with <base>, where your branch left
  <main branch>, under config <version>`, and
  each finding: its id (`f-` and 16 hex digits) and how the pair was found, `proof` or
  `cosine 0.912 (<embedding model>)`; the `new` and `match` code as `file:start-end symbol`,
  with `(base 43-60)` when its place in the base commit differs (and the old path, if the file
  was renamed, and the base function's name, if it is another), or `(all lines new)`
  ([what the base lines are](../reference/diff-check-pipeline.md#findings-schema));
  a `lines:` line when the matched lines are not both sides whole; a
  `proof:` line when equal hashes prove the copy, verbatim or renamed
  ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)); and a `company:` line when
  other code matches what the pair shares (`the match and 2 other functions share the run at
  new lines 12-15, 3 functions in 2 files and 1 module` for a proven copy, counting the match;
  `at least 9 other units near the new
  one, …` for a pair found by its embedding score; the
  [findings schema](../reference/diff-check-pipeline.md#findings-schema)). These are facts
  only: nothing judged the pair, every finding is printed, and the coding session decides
  each one ([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md)).
  `toki check: none` prints the `compared with` line too.
- `toki check: not checked: …` — the commit your work is compared with has no function
  large enough to index, so there is nothing to compare the work with, not even itself.
- `toki check: failed while <what it was doing>, so your work was not checked` — the next
  line gives the reason and its fix ([Troubleshooting](#troubleshooting)). The check only
  reports, so work goes on.

Warnings follow, each on a line starting `toki check: warning:`, then where the run was
saved, and, when it showed a finding, the rules: what each line of a finding
states, how to decide it (keep both by default; reuse or extract only on evidence), how to
act on it and record it with `toki answer`
([below](#record-and-count-the-answers)), and what the report holds. They come with the
installed toki, so they are as new as the tool; `toki instructions --decide` prints them
alone
([ADR-0042](../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)).
A check that failed, was not checked or found nothing prints none, and `--json` never
carries them. A failed check still exits 0, so a session goes on;
the exit codes and the `--json` document are in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy).

It changes no ref, index or working file: the snapshot of the work is a commit nothing points
at, which git prunes later.

### Check one commit against another

```bash
toki check --commits HEAD~1..HEAD
```

checks the last commit against the one before it: commit B against commit A, as given, not
against the commit where B left A, and with no snapshot. A's index is made the first time,
as above. Both sides must name commits, and `--main` may not be given with it (exit 2), since
the main branch plays no part.

### What a run saves

Everything goes under the home, the folder (outside the repository by default) where toki keeps
indexes and saved runs: `--home DIR`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else
`~/.local/share/toki`. Each repository has one folder there, which `toki status` names on
its `home:` line: the indexes and store in `data/`, and one folder per check under `runs/`,
whose files the check lists as it ends (with findings, the rules follow that line). Runs
quote the code they checked. A home inside the repository it checks is allowed: toki writes
a `.gitignore` into its folder there, so git ignores it: `git add -f` still adds it, `git
clean -x` deletes it, and a tool that copies the tree without reading `.gitignore` takes the
runs with it.

How it grows: toki keeps the latest index of each of the last five commits it indexed (per
config and embedding model) and removes older ones itself. Saved runs are never removed:
each holds the findings and the patch of the work it checked, so the `runs/` folder grows by
one small folder per check. `toki history` counts them; delete old run folders by hand when
you no longer want them counted
([backlog](../backlog.md#saved-runs-are-never-pruned)). The folder is named after the
repository's git directory, so a repository that moves gets a new folder, and its history
starts over there; move the old folder to the name `toki status` gives to keep it. Where each piece lives and how
long it is kept is in the [architecture reference](../reference/architecture.md#persisted-state);
what a run folder holds, in the
[pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy).

### Record and count the answers

The coding agent decides each finding, makes any change it calls for without asking
([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)), and records its decision, with evidence:

```bash
toki answer f-3c2a --agent --decision keep --evidence 'src/cart.ts:12 rounds; src/order.ts:30 does not'
```

`--decision` is `reuse` (call the existing code), `extract` (move one implementation where
both can use it) or `keep` (keep both). No one has to review the findings, but you
may answer any of them, and only your own words are recorded as your answer:

```bash
toki answer f-3c2a copy --changed
toki answer f-3c2a not-copy --note 'a guard, not a rule'
```

`copy` or `not-copy` says whether the finding names code that really is a copy or a re-write,
worth changing or not (`right` and `wrong`, the words before 0.10.0, are still taken); `--changed` or `--no-change`, whether it led to a change the user
approved; `--planted`, that the copy was planted as a test, so the finding counts for
nothing. `--planted` cannot be taken back with another answer: edit or delete the run's
`answers.json` by hand ([backlog](../backlog.md#an-answer-cannot-undo---planted)). The [definition of done](../definition-of-done.md#3-it-proves-useful-on-real-work)
owns what they mean. The user's answer needs `copy` or `not-copy`; any other field not given
keeps what an earlier answer gave it, and the output says which fields an answer changed and
whether `toki history` counts it (it counts the user's answers, under the config of the run
that holds them, and leaves out a copy planted as a test). `toki answer` writes into the
latest run that showed the finding (`--run` names another), so it works after a fix made the
finding go away; it takes the start of an id when no other finding's id starts so.

To count the answers across the repository's saved runs:

```bash
toki history
```

It checks nothing. It counts the runs saved under the config's version and overrides
(`--config` names another), as the definition of done asks, and `--json` lists each finding no
person answered (`not_yet_read`). Runs saved under another config are named, not counted:
after `toki setup` writes a `.toki/config.toml` with `source_roots`, earlier runs (made under
plain `v6`) count under `v6`, so `toki history --config v6` shows them. What it counts is in
the [pipeline
reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy). The report
holds no code and no finding's text: of a private repository's report, copy only the counts
into this repository
([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decisions
8 and 9).

Three things it cannot see, to check by hand: whether a coding session was held up by a failure
that saved no run; whether a user answer is the user's own word; and a test session whose
planted copy was missed, which shows no finding and so counts as a branch.

## Add the check to a repository

To have a repository's coding sessions run `toki check` by themselves, set it up:

```bash
cd path/to/repo
toki setup
```

It finds the main branch and the source folders (the top-level `src`, `lib`, `app`, `apps`,
`packages` and `source` it finds; with none, it names none, and every file's module is its
top-level folder, which `toki status` says), then offers up to four files, showing each and
asking before it writes:

- `.toki/config.toml` — `extends = "v6"` (`"v6-cpu"` where toki is installed with the
  CPU-only torch) and the `source_roots` it found, and the main
  branch when you name it with `--main BRANCH`, so that later commands find it without
  `--main` ([the repository's own config](../reference/configuration.md#the-repositorys-own-config));
  one already there is kept.
- the toki section of `CLAUDE.md` or `AGENTS.md` — the text `toki instructions` prints,
  about 20 lines: when a session runs the check, that it only reports, to follow the
  rules the check prints after its findings (and to run `toki instructions
  --decide` when a check prints findings and no rules), that what to do about a finding,
  a code change included, is the session's own decision, and to report what it changed or
  would change and how many it kept. The rules themselves are not in
  it: they come from the installed toki with each check. A toki section already there is
  replaced with the current one, never added twice, so run `toki setup` again to take a
  newer toki's text.
- with `CLAUDE.md` only, two skills. `.claude/skills/toki-check/SKILL.md` is one a Claude
  Code session can open when its branch changes code and a commit is near: start `toki
  check`, follow the rules it prints, record each decision, report what came of it. It holds
  no decision rule, and it does not replace the section. `.claude/skills/toki/SKILL.md` is for
  every other request: which command answers it, and how to
  [sweep the repository](./running-a-sweep.md) and decide the groups. Each file is toki's
  whole: one that differs from the installed toki's text is replaced, so a skill of your own
  named `toki` needs another name first. `--no-skill` leaves out both; with `AGENTS.md`
  neither is offered.

Which file gets the section: the one `--instructions` names, else the one of `CLAUDE.md`
and `AGENTS.md` the repository has, else, when it has both, the one that holds a toki
section. It asks which only when that leaves both or neither; that question only picks the
file. Each file then gets its own `[y/N]` question, which says whether it creates the file,
adds the section or replaces the one there (a replaced section loses any edits made to it).
An answer it does not take is asked again, with the answers it takes. Where one of the two
files is a symbolic link to the other they count as one file, and setup writes through the
link. `--yes` writes them all without asking. With no terminal, or with `--json`, and no
`--yes`, it asks no one, writes nothing and prints what it would write. `--config` here
names the shipped config the new `.toki/config.toml` extends (`v6` by default, or `v6-cpu` with the CPU-only torch), not a file;
`--main` and `--config` apply only to a new `.toki/config.toml`, and the summary says when
they were not applied to one it kept. It ends with a line for each file not written and why,
then the checks of `toki status`. It never commits: after it writes, commit
`.toki/config.toml`, the section and the skills, so every clone has them (the summary's
`next:` line names the files). When those checks refuse the config or the home, it exits 2
and `next:` says to fix that first. Nothing goes in `.gitignore`: toki writes nothing else in the
repository.

When the repository's config names a hosted embedding service, `toki status` shows the
service's host, its address and the variable your key is read from, and `toki check`,
`toki index` and `toki sweep` name them before they send any code. A repository's config
decides where your code and key go, so read `.toki/config.toml` before you run toki in a
repository you don't trust ([hosted embedders](../reference/configuration.md#hosted-embedders)).

The section names the installed `toki` command and no path, so `toki` must be on the `PATH`
of the machine the sessions run on ([Install toki as a tool](./installing-toki.md)). It
tells a session to add `--main <branch>` where the main branch is not found by itself.

## Check it worked

`toki check` prints `toki check: none` or its findings as its first line, not `failed` or
`not checked`, and the run's `findings.json` has `"status": "ok"` and
`counts.units_checked` above 0 when the work touches a function large enough to index. Work
that only touches tests, generated files or short functions checks nothing and gives no
findings, which is correct. A short function is not indexed either, so a statement repeated
across several short functions is not seen: leave that case to the review
([backlog](../backlog.md#a-statement-repeated-across-small-functions-goes-unseen)).

## Undo it

To remove toki from one repository, delete the repository's folder under the home
(`toki status` names it on its `home:` line), and delete from the repository the files
`toki setup` wrote: `.toki/config.toml`, the `## Duplicate check (toki)` section of
`CLAUDE.md` or `AGENTS.md`, `.claude/skills/toki-check/` and `.claude/skills/toki/`. Nothing else is written, but
the snapshot objects git prunes later and the model weights in `~/.cache/huggingface`, which
other repositories share. To remove toki wholly, see
[Install toki as a tool](./installing-toki.md#undo-it).

## Troubleshooting

A failed check prints `toki check: failed while <what it was doing>, so your work was not
checked`; the line under it is the reason, ending with its fix. The run's `run.json` and
`findings.json` hold the same in `failure`. `toki status` shows most of these problems
before a check meets them. Problems with the install (a package that "is not installed") are in
[installing's troubleshooting](./installing-toki.md#troubleshooting), and a store toki
refuses after an upgrade in [upgrading's](./upgrading-toki.md#troubleshooting).

### "The index it uses may be missing or damaged; rebuild it with toki index … --rebuild"

The index of the commit your work is compared with is damaged or incomplete: a file of it is gone, or what it holds does not
fit together. Run the command the line gives, then check again. `toki sweep` ends the same
message with "rebuild it with" and the command.

### "no main branch found: origin/HEAD names none, and there is no main or master branch, …"

toki found no main branch, so it had no commit to compare the work with: nothing was checked.
Name the repository's main branch, `toki check --main develop` say, or save it once: run
`toki setup --main develop` before the repository has a `.toki/config.toml`, or add
`main = "develop"` under `[repository]` in the one it has. `toki status` checks the same.

### "no file in the work checked is one toki parses …"

A warning: no file in the work checked is TypeScript or Python, so there is nothing to
compare. `toki status` says the same as "no file at HEAD …". When toki reads some of the
files but `exclude_globs` drops them all, the warning is the next one.

### "exclude_globs drops every file … that toki parses, by …"

A warning: every file toki reads under the
[`source_roots`](../reference/configuration.md#fields) directories matches a glob in
`exclude_globs`, and the warning names each glob with how many files it drops. When toki
reads no file outside the roots either, it names the globs that drop any file in the work
checked, since a check then has nothing to compare with. When the
files it names are your code, not tests or generated files, set `exclude_globs` in the
repository's `.toki/config.toml` so that it keeps them; a file that sets `exclude_globs` needs
a version of its own too ([configuration guide](./changing-the-configuration.md)). (A Python
repository on `v4` loses every file under a folder named `build` or `migrations`; extending
`v5` or `v6` keeps them.) When toki reads
files outside the roots, the warning adds the fix for the case where the code is there and
the roots hold only tests or vendored code: name the source folders in `source_roots`, as
for "no file is under a source_roots folder (…)" below. `toki status` says the same at
HEAD.

### "HEAD and … share no commit, so there is no commit to compare your work with: …"

The branch did not start from the main branch toki found. Name the one it started from with
`--main`, or check two commits with `toki check --commits A..B`.

### "no file is under a source_roots folder (…)"

A warning; the check still ran. No file in the work checked lies under a directory the
config names in [`source_roots`](../reference/configuration.md#fields) (`src` in the
shipped configs), at any depth, or none there is one toki reads ("no file under a
source_roots folder (…) is one toki reads"; a file there that toki reads but
`exclude_globs` drops gets the warning above), though one elsewhere is. The index still
holds every file toki reads, wherever it is: only the modules are off. Where the repository has no
[module map](../reference/diff-check-pipeline.md#the-module-map-override-file), a file's
module (the files toki treats as one part of the code) is then its whole top-level folder,
which is how a `company:` line counts
modules. Name the source folders in the repository's `.toki/config.toml`, as
the warning says; `toki setup` writes one with the folders it finds.

### "another toki run has held this repository's lock (…) for over … s: …"

Another run made or pruned the index for longer than `--wait`. Run again once it ends, or
give `--wait` more seconds.

### "the check used up its … s of time; …"

The check ran past `time_budget_s` (1800 s in the shipped configs from `v1` on; 120 s in
`v0`), after the index it compares with was found or made; the first line names the step
that used the time. Try a smaller diff,
or raise `time_budget_s` where the message says: the config file the check ran under, or,
when the repository has none, the `.toki/config.toml` that `toki setup` writes.

### "unknown model '…'; known: …"

The config's `embedding_model` is mistyped or not a supported model. Check it against the
[configuration reference](../reference/configuration.md).

## Related docs

- [Install toki as a tool](./installing-toki.md) — the installed command, the first run, and
  removing toki
- [Run a sweep](./running-a-sweep.md) — the copies across a whole repository
- [Architecture](../reference/architecture.md) — the home and where code leaves the machine
- [Configuration](../reference/configuration.md) — every field, what each config version
  sets, and a repository's own config
- [Upgrading toki](./upgrading-toki.md) — after an upgrade
