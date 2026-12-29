# FAQ

## Which languages are supported?

TypeScript and Python (`.ts`, `.mts`, `.cts`, `.tsx`, `.py`, `.pyi`), including mixed-language
repos. The default `v6` config handles both, excluding tests, stubs, generated code,
migrations, and build output. Parsers sit behind a port interface, so new languages can be added as
adapters—each needs its own noise filter and a fresh calibration of the cut.

## Should I run `check` or `sweep`?

Both—they solve different problems. Your coding agent runs `toki check` on every branch to
catch clones while fixing them is still a single edit. You run `toki sweep` periodically to
find and clean up duplication already sitting in the codebase. On an existing codebase, run a
sweep first: a check never reports the clones that were there before your diff. See
[Sweeping a repository](sweep.md).

## Why wasn't an obvious duplicate detected?

Usually one of four reasons:

- **Too short:** Functions under 5 statements and blocks under 3 aren't embedded, and hash
  proofs require 4 consecutive statements. One-liners repeated across tiny helpers won't be
  flagged—leave those to code review.
- **Excluded:** Tests, type declarations, generated files, and vendored code are skipped, as
  is code outside `source_roots` during a sweep.
- **Too divergent:** Pairs are only emitted if their cosine hits `0.70` (in `v6`) or a hash
  proof matches. Heavy rewrites that land further apart in embedding space are missed.
- **Outside the diff:** `toki check` only inspects functions and blocks touched by your diff. A duplicated
  block inside a modified function won't be checked if your edit didn't touch that block.

## Why does `toki check` only flag my code?

By design. It only evaluates functions and blocks touched by your diff so you aren't blamed
for pre-existing tech debt. To audit the whole repo, run [`toki sweep`](sweep.md).

## Why does a finding I marked `keep` keep coming back?

Automatic suppression isn't implemented yet, so `keep` pairs reappear whenever a diff touches
them. Finding IDs stay stable until either side's code, file or name changes, so your agent can
recognize them.

## Most findings aren't clones. Is something broken?

No. The `0.70` cut is intentionally low because a tighter cut immediately drops real
clones. As a trade-off, roughly 4 in 5 cosine findings aren't clones. Your agent inspects
each pair and defaults to `keep`. `proof` findings, on the other hand, are deterministic
copies.

## How fast is `toki check`?

The first run makes the index of the commit your work is compared with (a few minutes,
slower on CPU). After that, checks take under a minute: 5–11 seconds in our trials. Coding
agents should still run it in the background.

## What does it cost?

`toki check` itself is free and runs locally—no paid APIs under the default config. The main
cost is the tokens and time your coding agent spends inspecting findings, which grows with
the number of findings it reads. See [Evidence and limits](evidence.md).

If you choose a paid hosted embedding service, it also charges per token: for your whole
codebase when the first index is made, for new or changed code in later indexes, and for
the changed code on every check. Changing the model or `embedding_max_tokens` embeds the
whole codebase again.

## Do I need a GPU?

No. The installer looks for an NVIDIA card and installs the CPU-only torch when there is
none; toki then runs a smaller local model on the CPU (the config `v6-cpu`), which is slower
than a GPU but indexes several times as fast as the default model would there. With a hosted model, the
install carries no torch at all.
Note that indexes made on a GPU aren't reused on CPU machines—each makes its own.

## Can I use a hosted embedding model?

Yes. Name any service with OpenAI's embeddings API (OpenRouter, OpenAI, a local Ollama or
LM Studio server) in your repo's config, and toki embeds there instead of
locally—handy on a machine without a GPU, or to try a larger code model. Your code then goes
to that service, so toki names it on every run that sends code. Expect to tune the cut:
`0.70` was measured for the local model only. See
[Configuration](configuration.md#hosted-embeddings) and
[Where your code goes](privacy.md#optional-hosted-embeddings).

## Is Windows supported?

No. toki relies on `flock` for file locking and requires Linux or another POSIX OS.

## Will toki modify my code?

No. `toki check` and `toki sweep` are strictly report-only. In your repo, only `toki setup`
writes files: it asks before each one, unless you give `--yes`. (`toki sweep --out FILE` writes
the report file you name.) Everything else toki writes goes in its home, outside your repo
unless you put it there. toki itself never edits code, but a coding agent following the toki
section may: it decides each finding and makes the change without asking. To require your
approval, say so in `CLAUDE.md` or `AGENTS.md`, outside the toki section.

## How much disk does toki use, and how do I clean up?

toki keeps indexes and saved runs in its home, outside your repo by default, one folder per
repo; `toki status` names it. It keeps the latest index of each of the last five commits it
indexed and removes older ones itself. Saved runs are never removed: each check adds one small
folder (its findings and the patch of the work it checked), which `toki history` counts. Delete
old run folders, or a repo's whole folder, by hand. To remove toki from a repo, also delete
`.toki/config.toml`, the toki section, `.claude/skills/toki-check/` and
`.claude/skills/toki/`.

## What happens if a check fails?

It prints `toki check: failed while …` with the cause and fix, then exits `0` so your coding
session isn't blocked. Running `toki status` catches most setup issues upfront.

| Error message | Fix |
|---|---|
| `toki: command not found` | Run `uv tool update-shell` and open a new terminal. |
| `… is not in a git repository` | `cd` into a Git repo, or pass `-C PATH`. (`toki check` exits `0` here; the other commands exit `2`.) |
| `no main branch found` | Pass `--main BRANCH`, or set `main` under `[repository]` in `.toki/config.toml`. |
| `the check used up its … s of time` | Check a smaller diff, or increase `time_budget_s`. |
| `The index it uses may be missing or damaged` | Run the `toki index … --rebuild` command printed in the output. |

## Why is it called toki?

A *toki* is a Māori adze: a stone blade—often *pounamu* (greenstone)—lashed to a wooden
handle. It's used to shape wood, hollow out a *waka* (canoe), dress a beam, or rough out a
carving—stripping away what isn't needed so the true form emerges. toki does the same for
your codebase: removing redundant copies so one implementation does the work of two.
