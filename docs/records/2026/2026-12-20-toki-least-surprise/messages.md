---
kind: record
date: 2026-12-20
status: current
---

# toki's messages after the least-surprise effort (for the user's review)

Every message toki can show a person, by command: read from the code at the end of S11
(`fix/toki-least-surprise`, on `main` at `8e9bd25`) for the user's review (A9 of the
[CLI redesign](../2026-12-06-cli-redesign/README.md); A13 of this effort), and brought up to
date since, as the [record](./README.md#after-the-sessions) says: the answer words `copy` and
`not-copy` (commit `eb4f589`), the fixes from the pull request's review, and those from the
user's review of this list (2026-12-21). `tests/test_messages.py` holds the messages as they
now read. The user signed the list off, as it reads here, on 2026-12-22. The walk-through that read them on a real repository, before those changes, is
[walkthrough.md](./walkthrough.md).

`<…>` is a value filled in at run time. A **Mark** is left only where something still reads
off; S12 or the backlog has each one. *(T)* means `tests/test_messages.py`, or another test
named there, asserts the text. Since S2 every failure goes through one path
(`model.reason_of`, `cli._run`), so no command prints a traceback, `[Errno N]`, a Python
class name or a part of toki's name; the test's filter checks the whole text each command
prints, on success and on failure.

---

## How a failure reads

`toki check` fails open, exit 0:

```
toki check: failed while <doing>, so your work was not checked
  <reason, ending with its step>
  [The index it uses may be missing or damaged; rebuild it with toki index -C <root> --rev <c> --rebuild …]   (any step whose error means a damaged index)
  The check only reports, so carry on with your work.
```

`<doing>`: reading the config · reading the repository · starting up · finding or making the
index of the commit your work is compared with · waiting for another toki run · loading the
index of the commit your work is compared with · reading the repository's modules · finding
the functions and blocks your work changed · leaving out changed code too small to compare ·
embedding the changed code · searching for similar code · leaving out pairs on the
pairs set aside as answered · comparing the similar code statement by statement · writing the findings.
A failure at no named step reads `toki check: failed, so your work was not checked`.

Every other command prints `toki <command>: <reason>` on stderr, or `toki <command>: bad
config: <reason>; fix it, or name another with --config`, or `toki <command>: bad home: …`;
`index` and `sweep` add "rebuild it with `toki index … --rebuild`" for a damaged index. With
`--json`, the same text on stderr and `{"status": "failed" | "bad_config" | "bad_home" |
"bad_command_line" | "stopped", "error": <the text>}` on stdout; `check`'s document has
`error` beside `failure`. A file or folder toki cannot use reads `cannot use <path>: <the
system's words>; <step>` (no room: "free some space on that disk, then run it again"; no
permission: "check that you can read and write it, then run it again"; missing: "check that
it is there, then run it again"; a file where a folder should be: "move it, then run it
again"). What only a bug can reach: `a bug in toki stopped it (<Class>: <text>); please
report it` *(T)*.

Exit codes, every command but `check`: 0 done; 1 it started and could not finish; 2 a bad
command line, config or home, or no repository; 130 stopped by Ctrl-C (`toki <command>:
stopped`). `check`: 0 after any valid command line; 2 a bad command line or home; 130.

## Every command

| When | Text | Mark |
|---|---|---|
| `toki` alone | the start guide: what toki is; check, sweep, status, setup, history, answer; low-level index ("make the index of one commit (check and sweep make it when needed)"), instructions; "The first check makes an index of the commit your work is compared with (every function and block in it), which takes a few minutes; later checks reuse it. check and sweep send code only to the embedding model, and the shipped configs' embedding model runs on this machine, so nothing leaves it." *(T)* | |
| `toki --help` | each command in a line (`setup`: "write the repository's toki config and the toki section, asking before each"); "global options (before the command or after it, where the command uses them)" | |
| exit codes in `--help` | "Exit codes: 0 done; 1 failed; 2 bad command line, config or home (the folder for indexes and saved runs, --home), or no repository; 130 stopped by Ctrl-C." (each command its own, `status`, `setup`, `check` and `instructions` worded for what they do) *(T)* | |
| `-C` help | "run in the repository at PATH (default: the one the current directory is in); a relative path given to another option is still read from the current directory" *(T)* | |
| `--home` help | "where indexes and saved runs go (default: $TOKI_HOME, else $XDG_DATA_HOME/toki, else ~/.local/share/toki)" | |
| `--config` help | "a shipped config's name, or a TOML file's path (default: the repository's .toki/config.toml, else v6)" | |
| `--main` help | "the main branch (default: the one the repository's .toki/config.toml saves, else the one origin/HEAD points at, else main, else master)" *(T)* | |
| `--wait` help | "how many seconds to wait while another toki makes or prunes this repository's index (default: 2400, which is 40 minutes)" *(T)* | |
| an option the command does not take, before or after it | the command's usage, then "toki <command>: error: unrecognized arguments: <given>"; exit 2 *(T)* | |
| `toki -C x` (no command) | toki's usage, "toki: error: unrecognized arguments: -C" *(T)* | |
| other bad command line | argparse: the command's usage, then "toki <command>: error: <argparse's words>" (e.g. `argument --wait: not a number of seconds, zero or more: 'abc'`) | |
| no folder | "there is no folder <path>: name a repository with -C PATH" *(T)* | |
| not a repository | "<path> is not in a git repository: run toki inside a repository, or name one with -C PATH" *(T)* | |
| git missing | "cannot run git (<why>): install git" | |
| no such commit | "no commit named '<rev>' in this repository: give a branch, tag or commit that exists (`git log --oneline` lists them)" *(T)* | |
| no merge base | "HEAD and <branch> share no commit, so there is no commit to compare your work with: name the branch it started from with --main, or check two commits with `toki check --commits A..B`" (`status` says it too) | |
| any other git failure | "git could not <what toki was doing> (git <subcommand>: <git's words>); check that `git status` works in this repository, then run it again" *(T)* | |
| home inside toki's checkout | "bad home: the home <dir> is inside toki's checkout, <tree>: runs and indexes quote the code checked, so they stay outside it; name a home elsewhere with --home or TOKI_HOME" *(T)* | |
| home inside the repository | none since D9's answer after the review: allowed, and git ignores it ([ADR-0043](../../../decisions/0043-a-home-may-be-inside-the-repository-checked-and-git-ignores-it.md)) | |
| lock held too long | "another toki run has held this repository's lock (<path>) for over <n> s: run again once it ends", and ", or wait longer with --wait SECONDS" only for a command that takes `--wait` *(T)* | |
| hosted embedding model in use | "toki <cmd>: sending code to <host> (<url>, the key in <ENV>\|no key), to embed it" | |
| making an index | "toki <cmd>: making an index of <the main branch\|commit>, which can take a few minutes" *(T)* | |
| progress (terminal) | "loading the embedding model (the first run downloads it)" · "reading files <n> of <total>" · "embedding code: <n> functions and blocks done" · "waiting for another run on this index" *(T)* | |
| old indexes not deleted | "toki <cmd>: indexed, but old indexes were not deleted (<reason>); they only take disk space, and the next new index tries again" | |
| config sets the judge's keys (a file) | "<path> sets <keys>, which toki no longer uses; delete the line(s)" *(T)* | |
| config sets the judge's keys (shipped) | "shipped config <v> sets <keys>, which toki no longer uses: it ignores them, and nothing needs doing" *(T)* | |
| Ctrl-C | "toki <command>: stopped", exit 130 *(T)* | |

## Config file (`.toki/config.toml`, or `--config`)

After `bad config:` or in a check's failure, with the path in front and "; fix it, or name
another with --config" at the end.

| When | Reason | Mark |
|---|---|---|
| unreadable | "cannot read <path>: <the system's words>" | |
| not TOML | "<path> is not valid TOML: <the parser's words, with line and column>" | parser's words |
| unknown shipped name, `--config` | "no shipped config named '<x>'; shipped: v0, …, v6 (for a file of your own, give its path, such as ./my.toml)" *(T)* | |
| unknown shipped name, `setup --config` | "toki setup: bad config: no shipped config named '<x>'; shipped: v0, …, v6; name one of them with --config, or leave it out" *(T)* | |
| `extends` not a name | "extends: <x> is not a shipped config's name; shipped: v0, …, v6" *(T)* | |
| `[repository]` not a table | "repository must be a table: a line [repository], with main = \"<branch>\" on the line after it" *(T)* | |
| `repository.main` not a branch | "main under [repository] must name a branch, such as \"main\"" | |
| unknown keys, near match | "unknown config keys: <k>; did you mean <near> for <k>?" | |
| unknown keys, no near match | "unknown config keys: <k>; the keys accepted are <~35 names>" | long |
| wrong type | "<key>: expected a whole number\|a number\|text\|true or false\|a list of text\|one of <choices>, got <the text \"x\"\|a list\|a table\|…>" *(T)* | |
| no version | "version is missing: set extends to the shipped config it builds on, or give it a version of its own" | |
| empty version | "version must not be empty; give it a name, such as \"v6-local\"" | |
| counts and ranges | "<key> is <v>; it must be 1 or more" · "…; it must lie between <low> and <high>" · "…; it must be 0 or more" · "time_budget_s is <v>; it must be more than 0 seconds" *(T)* | |
| hosted + alignment | "alignment_enabled needs a local embedding model, and <m> is a hosted one; set alignment_enabled = false" | |
| instruction + alignment | "embedding_instruction cannot be set with alignment_enabled = true: alignment reads the code without the instruction; leave embedding_instruction empty, or set alignment_enabled = false" | |
| instruction blank | "embedding_instruction must not be only whitespace; leave it empty" | |
| instruction + hosted | "embedding_instruction is not built for a hosted embedding_model <m>; leave it empty or use a local model" | |
| url scheme | "embedding_url must start with https:// or http://" | |
| key env without url | "embedding_key_env is set but embedding_url is empty; set the service's address or leave embedding_key_env out" | |
| hosted limits negative | "<key> is <v>; it must be 0 or more, or left out for the default" | |
| hosted limits, local model | "<key> is for a hosted embedding model; a local model <m> has its own limits, so leave it out" | |
| shipped version, own values | "version: '<v>' is a shipped config's version, and this file's values differ from it; set extends = \"<v>\" and only the keys that differ, or give the file a version of its own" | |
| `extends` + shipped version | "version: '<v>' is a shipped config's version; give this file a version of its own, such as \"<base>-local\", or leave version out and set only source_roots, time_budget_s (and the [repository] table)" | |
| `extends`, index keys, no version | "<keys>: a key that changes how an index is made needs a version of its own in this file (such as version = \"<base>-local\"); without one, set only source_roots, time_budget_s (and the [repository] table)" | |

## check

| When | Text | Mark |
|---|---|---|
| description | "Check the work on your branch, committed or not (untracked files included), against the commit where it left the main branch; or check commit B against commit A. It looks for code that copies or re-writes code already in the repository. It makes the index of the commit it compares with first when there is none, prints the findings and saves the run. Report-only: it changes nothing in the repository." *(T)* | |
| examples | "toki check" the work on your branch, committed or not · "--main develop" the same, for a branch cut from develop · "--commits HEAD~1..HEAD" the last commit, against the one before it · "-C ~/code/shop" a repository elsewhere *(T)* | |
| `--commits` not A..B | "toki check: error: argument --commits: not two commits as A..B: '<x>'" | |
| `--commits` with `--main` | "toki check: --commits A..B compares B with A, not with the main branch; leave out --main, or --commits" *(T)* | |
| no main branch | "no main branch found: origin/HEAD names none, and there is no main or master branch, locally or on origin; name this repository's main branch with --main, or save it as `main` under [repository] in .toki/config.toml" *(T)* | |
| `--main x` not found | "no main branch 'x', locally or on origin; name a branch that exists with --main, or save it as `main` under [repository] in .toki/config.toml" *(T)* | |
| out of time | "the check used up its <n> s of time; to give it longer, raise time_budget_s in <the file the config came from>" (or: write a config file that extends the shipped one and name it with --config; or run `toki setup`, then raise it); the "failed while" line names the step that used the time *(T)* | |
| no index of the commit | "there is no index of <c> for config '<v>' and embedding model <id> (indexed: …); make one with `toki index --rev <c>`, with the same -C, --home and --config as this run" *(T)* | |
| index incomplete | "the index of <c> is incomplete: it lacks data it needs to compare code, for config '<v>' and embedding model <id>", then the rebuild line | |
| nothing to compare with | "toki check: not checked: the commit your work is compared with, <c>, has no function large enough to index in a file toki reads (tests and generated or vendored files are left out), so there is nothing to compare your work with" | |
| outcome | "toki check: <n> finding(s)" / "toki check: none", then "  compared with <c>, where your branch left <main>, under config <v>" (with `--commits`: "  compared with <c> under config <v>") *(T)* | |
| warning: globs drop everything | "exclude_globs drops every file <in the work checked\|under a source_roots folder (<roots>)> that toki reads, by <glob> (<n> files), …, so a check has nothing to compare your work with. If they are your code, set exclude_globs in the repository's .toki/config.toml so that it keeps them; a file that sets exclude_globs needs a version of its own too" | |
| warning: source folders empty | "no file is under a source_roots folder (<roots>), so a file's module (the files toki treats as one part of the code) is its whole top-level folder, unless .toki/modules.toml names its module; name this repository's source folders in source_roots, in its .toki/config.toml (with extends naming the config it builds on, such as extends = \"v6\")" | |
| warning: nothing toki reads | "no file in the work checked is one toki reads and exclude_globs keeps, so a check has nothing to compare your work with; toki reads only TypeScript and Python files, so run it in a repository that holds some" | |
| saved | "Run saved in <dir> (<files>)" | |
| findings | each finding, then the rules (ADR-0035, ADR-0042; the rules now say a finding may start with `proof`, a cosine, or both) | |

## Embedding (check, index, sweep, status)

| When | Text | Mark |
|---|---|---|
| unknown local model | "unknown model '<m>'; known: microsoft/unixcoder-base, Qwen/Qwen3-Embedding-0.6B, Alibaba-NLP/gte-modernbert-base; set embedding_model to one of them" *(T)* | |
| model takes no instruction | "<m> takes no instruction; leave embedding_instruction empty, or use a model with an instruction format: Qwen/Qwen3-Embedding-0.6B" | |
| a package missing | "<package> is not installed; toki's install is incomplete; reinstall it: `uv tool install --reinstall git+https://github.com/redazzo/toki` (in a checkout: `uv sync`)" | |
| model cannot load | "cannot load the embedding model <m>: <why, the first sentence of what transformers said>; the first run downloads it from Hugging Face, so check the network connection and the free disk space, then run it again" *(T)* | |
| out of memory | "the embedding model ran out of memory on the <GPU\|CPU>; another toki run or program may be using it: run one check, index or sweep at a time, then run it again" *(T)* | |
| model fails otherwise | "the embedding model failed on the <GPU\|CPU>: <why>; please report it" | |
| text too long (a bug) | "code of <n> tokens is over the <max> the embedding model takes in one text, though toki splits longer code before it embeds it; please report it" | |
| one function only | "the commit has only one function or block toki can index, and an index needs two or more to compare: commit more code, or index another commit" *(T)* | |
| not a number | "the embedding model gave a vector holding a value that is not a number, so none of this batch was kept; run it again, and if it happens again, please report it" | |
| one character too long | "one character is over the <n> tokens the embedding model takes in one text, so the code cannot be split to fit; raise embedding_max_tokens in the config if it sets one, else please report it" | |
| key over http | "embedding_url would send <ENV> in clear text to <host>: use https://, or http:// only for a server on this machine" | |
| max tokens set for a model toki knows | "embedding_max_tokens is set, but toki knows how long a text <m> takes and measures code as the model does: delete embedding_max_tokens from the config" | |
| unknown hosted model | "toki does not know how long a text <m> takes: set embedding_max_tokens in the config to its limit in tokens, as the service's documentation gives it" | |
| batch under limit | "embedding_batch_tokens <n> is under the token limit <l>, so a long text could not be sent: raise it, or lower embedding_max_tokens" | |
| bad url | "embedding_url is not a valid address (<why>): give the service's full address, such as https://api.example.com/v1/embeddings" | |
| url with no host | "embedding_url names no host: give the service's full address" | |
| key unset | "<ENV> is not set: set it to your key for <host>" | |
| key with spaces | "<ENV> holds a space, a control character or a non-ASCII character inside the key: set it to your key for <host> alone" | |
| tokenizer won't load | "cannot load <name>, which toki needs to measure code for <m>: <why>; the first run downloads it …, then run it again" | |
| redirect | "the service at <host> answered HTTP <code>, a redirect to <url>; toki follows no redirect: set embedding_url to the service's own address" | |
| refused | "the service at <host> answered HTTP <code>: <its words>; <step: 401/403 'check that <ENV> holds a valid key for <host>' (or 'it wants a key: set embedding_key_env …'), 404 'check embedding_url … and embedding_model', 429 'wait a while, then run it again', 5xx 'run it again later', else 'check embedding_model and embedding_url in the config'>" *(T)* | |
| network down | "cannot reach the service at <host>: <in words, e.g. its name could not be looked up>; check the network connection and embedding_url, then run it again" *(T)* | |
| service error | "the service at <host> answered with an error: <its message>; check embedding_model and embedding_url in the config, and your account with the service" | |
| odd reply | "the service at <host> gave an answer that is not a list of embeddings; check that embedding_url is the service's embeddings address, such as https://api.example.com/v1/embeddings" | |
| wrong count | "the service at <host> gave <n vectors of m numbers> for <k texts>, where toki expected <…>; check that embedding_model names an embedding model, then run it again" | |

## Index and store (check, index, sweep, status)

| When | Text | Mark |
|---|---|---|
| store cannot be used | "toki's store <path> cannot be used (<SQLite's words>): <step by kind: another program holds it: run again once that ends · free some space on that disk · check that you can write it, or name another home with --home · it is damaged: move it away, or name another home with --home · …>" *(T)* | |
| not a toki store | "<path> is not a toki store: move it away, or name another home with --home" | |
| another format version | "<path> is a toki store of format version <v>, and this toki reads only format version 7. Deleting it loses what it saved, the code it embedded and the records of its indexes and runs; later runs make the index again. To delete it: `rm -f <path> <path>-wal <path>-shm`" *(T)* | |
| recording fails | "cannot record the new index (index <id>): <the store's words and step>" | |
| index deleted meanwhile | "the index it was reading (index <id>) was deleted meanwhile by another toki run, which made a newer one; run it again" | |
| save fails | "cannot save the index to <dir>: cannot use <path>: no space left on device; free some space on that disk, then run it again" | |
| a file missing | "the index in <dir> is missing its file <name>" + rebuild | |
| load fails | "cannot load the index from <dir>: <reason>" + rebuild | |
| damaged | "the index in <dir> is damaged: its <function\|block> files hold <n> vectors and <m> names" + rebuild · "the index is damaged: toki's store does not hold some of the functions and blocks it names, such as <id>" + rebuild · "the index is damaged: it holds no vector for <id>" + rebuild · "the index was made by an older toki, which did not record each function's size" + rebuild *(T)* | |
| lock fails | "cannot lock the indexes in <dir>: <reason>" | |
| old indexes not listed or deleted | "cannot list the indexes in <dir>: <words>" · "cannot delete, in <dir>: <names>" (inside the "old indexes were not deleted" warning) | |
| a pair answered under another model | "a pair set aside as answered was saved with an embedding model whose vectors have <n> numbers, and this config's have <m>: run under the embedding model it was saved with, or give this config a version of its own" | |

## status

| When | Text | Mark |
|---|---|---|
| description | "Show what `toki check` and `toki sweep` would use in this repository: the main branch, the config and where it comes from, the home and its indexes, the embedding model and whether it is downloaded, and whether the source folders the config names hold the code. Each problem comes with its fix. Changes nothing, and makes no network or model call." *(T)* | |
| header | "toki status: <n> problem(s) to fix first, each with its fix below" / "toki status: ready; toki check and toki sweep can run here" | |
| repository | "<root>, branch <b> at <c>" / "<root>, a detached HEAD at <c>" / "<root>, no commit yet" + "a check compares your work with a commit of the main branch; commit some code first" | |
| main branch | "<name>; your work is compared with <c>" / "not found" + the no-main text | |
| config | "<v>, from the repository's .toki/config.toml[; it sets <key> = <value>, …]" / "<v>, shipped with toki; this repository has no .toki/config.toml of its own, which toki setup writes" / "<v>, from <path>; the repository's .toki/config.toml is not used, as --config names another" / "cannot be read" + reason | |
| home | "<dir>, <n> saved run(s) of toki check" / "<dir>, not made yet; the first check makes it" / "refused" + reason / **new:** "<dir>, not made yet" + "<folder> cannot be written, so a check cannot save its index or runs there; make it writable, or name another home with --home or TOKI_HOME" *(T)* | |
| index | "none made yet; the first check makes one, which takes a few minutes" / "<n> index(es) in <dir>; the commit your work is compared with has one" / "…; none yet of <c> under this config, so the next check makes it, which takes a few minutes" / "the store in <dir> cannot be used" + reason | |
| embedding model | "<m>, downloaded" / "<m>, not downloaded yet; making the first index downloads it" / "<m>, an API: nothing to download[; at most <n> tokens a text, from <source>]" | |
| embedding service | "<host> (<url>, the key in <ENV>\|no key)" | |
| source folders | "<roots>: <n> of the <k> files at HEAD are under them, <p> of them in a language toki reads" / "none named, so a file's module (the files toki treats as one part of the code) is its whole top-level folder; <p> of the <k> files at HEAD are in a language toki reads" *(T)* (+ the source warnings under check) | |

## setup

| When | Text | Mark |
|---|---|---|
| description | "Set up this repository for toki: find its main branch and source folders, write .toki/config.toml (extending the shipped config --config names, default v6) unless it has one, and put the section that makes its coding sessions run `toki check` in CLAUDE.md or AGENTS.md, replacing a toki section already there. With CLAUDE.md it also writes a skill that runs the check, .claude/skills/toki-check/SKILL.md, replacing any other text there, unless --no-skill is given. It asks before each file on a terminal; with --yes it writes them all; with neither it writes nothing and prints what it would write. It never commits, and writes no data in the repository. It ends with the checks of `toki status`. …" *(T)* | |
| `--config` a file | "toki setup: --config names the file <x>, but setup writes a .toki/config.toml that extends a shipped config; name one, such as --config v6, or leave --config out" *(T)* | |
| **new:** `--main` naming no branch | "toki setup: no branch '<x>', locally or on origin, so it wrote nothing; give --main a branch that exists, or leave --main out to find the main branch" (exit 2; not in a repository with no commit, nor when the config is kept) *(T)* | |
| a file it cannot read or write | "toki setup: cannot use <file> (<the system's words>), so it wrote nothing\|wrote <a and b>, then stopped; <step>" *(T)* | |
| not UTF-8 | "toki setup: cannot use <file> (not UTF-8 text at byte <n>), so it wrote nothing; save it as UTF-8 text, then run it again" *(T)* | |
| which file? | "toki setup can put a short section in CLAUDE.md or AGENTS.md that makes coding sessions run toki check; it shows the section and asks before it writes." then "Which file gets it? [1 CLAUDE.md, 2 AGENTS.md, N neither]" (only when the repository has both or neither and neither or both hold a section) | |
| an answer it does not take | "toki setup: answer 1 for CLAUDE.md, 2 for AGENTS.md, or n for neither (a blank answer is n)" / "toki setup: answer y or n (a blank answer is n)", then asked again *(T)* | |
| each file | "toki setup would create <f> with:" / "would add this section at the end of <f>:" / "would replace the toki section of <f>, and any edits made to it, with:" / "would replace <f>, and any edits made to it, with:", then "Create <f>? [y/N]" / "Add the toki section to <f>? [y/N]" / "Replace the toki section of <f>? [y/N]" / "Replace <f>? [y/N]" | |
| header | "toki setup: wrote <a, b and c>" / "toki setup: wrote nothing, as no one could be asked; run `toki setup --yes` to write what is shown below, or run `toki setup` on a terminal to be asked" / "toki setup: wrote nothing, as you said no" / "toki setup: nothing to write; this repository is set up" / "toki setup: nothing to write, but the checks below found a problem" (its config or home is refused; exit 2) *(T)* | |
| lines | "  main branch:    <name>\|not found; …" · "  source folders: <roots>\|none of src, lib, app, apps, packages, source" | |
| per file | would be created / created / not created, as you said no · would get the toki section / toki section added / left as it was, as you said no · would have its toki section replaced with the current one / toki section replaced with the current one · would be replaced with the current one / replaced with the current one · already holds the current toki section · already the current one · kept as it is; the checks below read it | |
| not offered | "CLAUDE.md or AGENTS.md: no toki section written, as you named neither file; `toki setup --instructions CLAUDE.md` or `toki setup --instructions AGENTS.md` adds one" · "<skill>: not offered, as the toki section goes in AGENTS.md, and the skill is for the coding sessions that read CLAUDE.md" · "…: not offered, as no file holds the toki section" · (`--no-skill`) | |
| not applied | "--main <x>: not saved, as .toki/config.toml is kept as it is; to change the main branch, set main under [repository] in it" · "--config <v>: not used, as .toki/config.toml is kept as it is; to extend another shipped config, change extends in it" | |
| next | "  next: commit <files>, so every clone of the repository has them; then `toki check` checks the work on your branch" / when the checks refuse the config or home, written or not: "  next: fix the problem the checks below name, then run `toki status` to see it is gone" *(T)* / with `--json`: "--json asks no one, so nothing was written: add --yes to write the files listed, or run `toki setup` on a terminal to be asked" | |
| end | the whole `toki status` text | |

## answer

| When | Text | Mark |
|---|---|---|
| description | "Record an answer to a finding `toki check` showed, in the saved run that last showed it (or the run --run names), for `toki history` to count. … The user's answer needs copy or not-copy (right or wrong, the words before 0.10.0, are still taken); any other field not given keeps what an earlier answer gave it, and one given again replaces it, as the output says. `toki history` counts only the user's answers, under the config of the run that holds them." *(T)* | |
| no id | "toki answer: error: argument FINDING: give a finding's id, as `toki check` printed it" | |
| mixed forms | "toki answer: --agent records the agent's answer, which takes no copy or not-copy; `toki answer --help` shows both forms" *(T)* | |
| agent half done | "toki answer: the agent's answer needs both --decision and --evidence; `toki answer --help` shows both forms" | |
| evidence alone | "toki answer: --evidence records the agent's answer: add --agent; `toki answer --help` shows both forms" | |
| no copy/not-copy | "toki answer: say whether the finding is a real copy (copy or not-copy), as the user answered it; `toki answer --help` shows both forms" | |
| no such run | "toki answer: this repository has no saved run '<x>' in <dir>; leave out --run to answer in the latest run that showed the finding" *(T)* | |
| no such finding | "toki answer: no saved run of this repository showed a finding '<x>'" / "toki answer: that run showed no finding '<x>'", then "; give the id `toki check` printed (`toki history` lists the findings not yet answered)" *(T)* | |
| ambiguous | "toki answer: '<x>' starts the ids of <n> findings (<ids>); give more of the id" *(T)* | |
| bad answers file | "toki answer: cannot read <run>/answers.json (<why: \"<id>'s right is \\\"yes\\\", not true, false or null\" · \"entry <n> of its findings has no finding_id or no user answer\" · …>), so `toki history` does not count its answers either and a finding that run showed cannot be answered; fix the file by hand, in the shape `toki check` wrote it, or answer in another run with --run" | |
| write fails | "toki answer: cannot use <run>/answers.json: permission denied; check that you can read and write it, then run it again" (the file asked for, no longer its temporary neighbour) *(T)* | |
| done | "toki answer: recorded the user's\|the agent's answer to <id>[, changing what an earlier answer said]", then "  a real copy: yes\|no\|not answered[ (was …)]", "  led to an approved change: …", "  planted as a test: …", "  decision: …", "  note: …" / "  evidence: …", then "Saved in <run>/answers.json[; `toki history` counts it under config <v>\|leaves it out of its counts, as a copy planted as a test\|cannot count it, as that run's config is not known]" *(T)* | |

## history

| When | Text | Mark |
|---|---|---|
| description | "Count the runs `toki check` saved for this repository under the config: runs (and how many failed), branches, findings shown, and how many a person answered, found a real copy, and acted on. A finding the user marked as planted as a test (`toki answer FINDING copy --planted`), and a branch that showed only such findings, are left out. Checks nothing. Runs saved under other configs are named, not counted." *(T)* | |
| header | "toki history: config <v>\|<v> with <key> = <value>, …, saved runs in <dir>" *(T)* | |
| runs | "  runs: <t> (<n> failed, <n> unfinished, <n> with no function to check)" | |
| branches | "  branches: <n> (with a run that checked a function; <n> more showed only findings planted as tests, left out)" | |
| findings | "  findings shown: <n> (<n> more planted as tests, left out)" · "  answered by a person: <n>, real copies: <n>" · "  led to an approved change: <n>" | |
| unanswered | "  not yet answered: <id>, last shown in <run>", then "  record the user's answer to one with: toki answer FINDING copy\|not-copy" | |
| other configs | "  other configs, not counted: <g> (<n> runs); …; to count one, name it with --config, or a file that extends it and sets the same" *(T)* | |
| **new:** config not read | "  not counted: <n> run(s) whose config could not be read, which no config counts" *(T)* | |
| skipped | "  skipped: <n> run(s) that cannot be read (left by an older toki, or damaged), first <run>: <why, e.g. run.json is missing, cannot be read or is not a JSON object>; nothing counts them, so fix each by hand or delete its folder" *(T)* | |
| changed not a copy | "  warning: <id> is marked as leading to an approved change but not as a real copy, so it is not counted as leading to a change; if it is a real copy, record it with `toki answer <id> copy --changed`" | |
| answers unreadable | "  warning: cannot read <run>/answers.json (<why>), so its answers are not counted; fix it by hand, in the shape `toki check` wrote it" *(T)* | |

## sweep

| When | Text | Mark |
|---|---|---|
| description | "Report the copies and near copies across one commit's code, in groups, each pair with its cosine (how alike the embedding model finds them, at most 1). It reads the commit only: work not committed is left out. Makes the commit's index first when it has none. Report-only, and sends code only to the embedding model." *(T)* | the outcome still does not say uncommitted work was left out (F62) |
| nothing in scope | "toki sweep: none of the <n> function(s)\|block(s) indexed is under the source folders the config names (<roots>), so none was swept; name this repository's source folders in source_roots, in its .toki/config.toml" | |
| `--out` not writable | "toki sweep: cannot write <out> (<why>); give --out a path you can write" *(T)* | |
| nothing to sweep | "toki sweep: nothing to sweep: <c> has no function large enough to index in a file toki reads (tests and generated or vendored files are left out)" | |
| outcome | "toki sweep: no group of copies to look at in <c>" / "toki sweep: <n> group(s) of copies to look at in <c>", "  under config <v>, cosines from <model>" | |
| each group | "<id>  <n> functions\|blocks (copies\|near copies), best cosine <x>", then "  <file>:<a>-<b> <symbol>" *(T)* | |
| written | "Report written to <out>" | |
| `.toki/sweep.toml` | ".toki/sweep.toml: " then "cannot be read: <git's reason>" · "not valid TOML (<why>)" · "unknown keys in the file: <k>" · "deliberate must be an array of tables ([[deliberate]])" · "deliberate entry <n> must be a table" · "unknown keys in deliberate entry <n>: <k>" · "deliberate entry <n>: paths must be a list of text" · "… paths needs two or more different globs" · "… bad path glob '<g>' (a path from the top of the repository, no '..')" · "deliberate entry <n> needs a reason"; each check ends "; each [[deliberate]] entry holds paths, two or more globs from the top of the repository, and reason, why the code is kept in each place; fix the file, commit it and sweep again" *(T)* | |

## index

| When | Text | Mark |
|---|---|---|
| description | "Make the index of one commit: every function and block in it, for check and sweep to compare code with. An index of the commit made under the same config and embedding model is reused unless --rebuild is given. A commit with no code to index is reported, not a failure." *(T)* | |
| `--rebuild` help | "make it anew even when the commit has an index, to replace a damaged one" | |
| examples | "toki index" index HEAD, or reuse its index · "--rev main" index the tip of main, which a check uses on a branch cut from it · "--rev main --rebuild" replace a damaged index *(T)* | |
| nothing to index | "toki index: nothing to index: <c> has no function large enough to index in a file toki reads (tests and generated or vendored files are left out)" | |
| already indexed | "toki index: <c> is already indexed (<n> functions and <m> blocks); --rebuild makes it again" | |
| made | "toki index: indexed <c>: <n> functions and <m> blocks from <k> files in <s> s" | |

## instructions

| When | Text | Mark |
|---|---|---|
| description | "Print the section for a repository's CLAUDE.md or AGENTS.md: when to run `toki check`, and to follow the rules it prints after its findings. With --decide, print those rules instead: how to decide and record each finding." *(T)* | |
| output | the section, or the rules (ADR-0042; reworded in S10, one line in S11) *(T: each option and answer word they name is one the tool takes)* | |

---

Not shown to anyone: the module-map errors (`.toki/modules.toml`) go only to the store's
event log, and the check carries on. Internal guards that only a bug can reach are left out
(they read "a bug in toki stopped it (…); please report it").
