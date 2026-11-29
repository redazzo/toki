# Fragment detection: generating `fragments-inline-v1` (not frozen)

The realistic copy set of the copy-judging effort (B2): copied logic a model writes inline in a
new function, as a coding agent copying existing code would. This entry generates it, reviews
it, splits it and freezes it. It runs no detector and no judge; S5 (search and judge under p1),
S6 (hand labels) and S7 (prompt p3) read its parts. On branch `test/fragments-inline-v1`, on
top of `11fcc7f`.

## Question

Can the generator give a set large enough for three disjoint uses, with every kept case one
that makes sense in its host? Everything in this section was written before any generation
call.

**Donors.** `experiments/fragment_inline.py` rule 1, without the rule that a donor holds no
sub-block passing F4 (the effort's Q14, option (b), 2026-11-29): with that rule only 81
functions pass at the pinned commit; without it 196 do (81 with no such sub-block, 115 with
one; 44 methods; `jsx` 55, `utils` 42, `helper` 34, `middleware` 34, the root 16, `router` 9,
`client` 6). Each case keeps `sub_blocks`, so the clean cases (`sub_blocks` = 0) can be
reported apart, as `fragments-v1`'s are. The draw takes the whole pool (`COUNT` 196, seed
`SEED`), one host per donor. Still version 1: no dataset was written under the old rule.

**Script.** `fragment_inline.py` SHA-256 `7c0adaea696cdf562d5111addc84cbddb5dbb712d0a165651fbd5e3a2d706e66`,
`reimplement.py` `955e99f3bc421bf5ff125569ca8cb817bb65005dd133990af391f6f7cd0a58be`, `llm.py`
`ed8e150e4223fd6b2cb508ac003ec78c8f899ca09f8dc15fe9207c28861cfba1`. Prompt v1, backend `cli`,
the default model (`sonnet`), 4 workers.

**Review.** Claude reads every kept case: the new function, its `purpose` and the host file.
A case is dropped, with a one-line reason in `datasets/fragments-inline-v1.review.json`
(rule 6), when any of these hold:

1. the function does nothing the host file plausibly needs (its purpose belongs to another
   module, or repeats what the host already does under another name);
2. the copied run plays no part in the function's work: its results are unused, or it sits
   beside the function's own statements without feeding them or taking from them;
3. the code would not run in the host: a name it uses is neither declared, imported nor in
   scope there (a type error alone does not drop a case, as in `fragments-v1`).

The user then spot-checks 10 kept cases drawn by seed (the effort's Q4) before the set is
frozen. A case the user drops is added to the review file and the set is rebuilt.

**Parts** (rule 7), drawn by seed after the review, with the clean and other cases spread over
the parts in proportion:

- `in_sample`: 30 cases, which S7 may read when drafting p3;
- `labels`: 50 cases, S6's, never judged before they are labelled;
- `held_out`: the rest, at least 60, S5's (judged under p1).

**Rule.** Freeze the set when at least 140 cases are kept after the review. With 120 to 139,
`in_sample` and `labels` shrink to 20 and 40 and the set is still frozen. With fewer than 120,
do not freeze it: v2 adds a second host per donor (Q14's option (a)), a new entry.

## Arms

None: one generation.

## Dataset snapshot

hono at the pinned commit (`experiments/target.py`); `fragments-inline-v1`.

## Config

The built-in `v0` config (`CONFIG_VERSION`), for F4 and the source roots.

## Metrics

Generation finished with no failed call (196 donors drawn, 196 answers, 4 workers). The split
then refused the set: `80 cases kept, under the 120 the parts need`, so nothing was written.
Rebuilt from the cache with `--limit 196` (no split, no calls):

| | count |
|---|---|
| kept | 80 (40 with `sub_blocks` 0) |
| `short_run` | 92 (63 functions, 29 methods) |
| `whole_function` | 20 |
| `no_unit` | 2 |
| `calls_donor` | 1 |
| `mentions_donor` | 1 |

`short_run` runs by size: 0 statements 9, 1: 23, 2: 19, 3: 14, 4: 27. Of the 92, 71 align at
least 80% of the donor's tokens to the new function (raw `difflib` matches over `_key` tokens),
14 between 50% and 80%, and 7 under 50%. Read by hand, a sample of them are copies the run
rule misses in two ways:

- **Nested.** The model wraps the donor in a local function or a callback of the new function
  (`resolveCallback` as a local `resolve`, `compareKey` as a `.sort` callback, `deepMerge` and
  `parseIPv6HexCode` as local arrows). The parser's flat statement list holds that closure as
  one statement, so the run is 1.
- **Edited mid-run.** One statement inserted or changed inside the copy splits the run
  (`runCallback`: 3 copied, `let result` inserted, a changed `const res`, then 4 copied), or
  the donor has few flat statements and the model replaced its last (`env`, `except`: 4).

Of the 20 `whole_function` rejections, 17 are the donor with under 20% tokens of their own:
right to reject.

The run rule on the same answers, as variants (not rules of v1, counted to choose the next
step): one uncopied statement allowed inside a run, floor 5: 102 kept (48 clean); two, floor 5:
111; none, floor 4: 107; one, floor 4: 127 (65 clean).

## Decision

Not frozen: 80 kept, under the rule's 120. The written fallback (a second host per donor)
was not taken: it repeats the run rule's misses and gives two cases a donor. Instead (the
effort's Q15, user, 2026-11-29): prompt v2 asks for the copied statements in the new
function's own body, not in a local function or callback, and the run allows one uncopied
statement inside it, floor kept at 5. That is `fragments-inline-v2`, in the entry
[2026-11-29-fragment-inline-v2](./2026-11-29-fragment-inline-v2.md). Copies nested in a closure
are a real kind this set no longer tests (backlog).
