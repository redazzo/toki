# Fragment detection: generating and freezing `fragments-inline-v2`

The realistic copy set of the copy-judging effort (B2), second try. The first,
[2026-11-29-fragment-inline-v1](./2026-11-29-fragment-inline-v1.md), kept 80 of 196 donors and
was not frozen: most rejected answers held a copy that the run rule missed, nested in a local
function or callback, or with one statement edited mid-run. This entry runs no detector and no
judge; S5 (search and judge under p1), S6 (hand labels) and S7 (prompt p3) read its parts. On
branch `test/fragments-inline-v1`, on top of `11fcc7f`.

## Question

Does v2 give a set large enough for three disjoint uses, with every kept case one that makes
sense in its host? Everything in this section was written before any v2 generation call.

**What changed from v1** (the effort's Q15, user, 2026-11-29):

- **Prompt v2** (`INLINE_SYSTEM_V2`): v1's text plus "Put those statements directly in the new
  function's body, among its own statements: not inside a local function, an arrow function or
  a callback you add around them."
- **The run** (rule 4) allows `GAP` = 1 uncopied flat statement between two copied ones; its
  size is its copied statements (floor `MIN_RUN` 5, unchanged), and `edited` counts the
  others. A statement nested in a compound one is its own flat statement, so an inserted `if`
  with a body is two.
- **`whole_function`** is now a run that spans every statement of the new function (with an
  edit inside it, the copy is still all the function holds).

Unchanged from v1: donors (196, the whole pool, without the sub-block rule; the effort's Q14),
one host per donor, seed `SEED`, backend `cli`, the default model (`sonnet`), 4 workers, the
v0 config. The v2 answers are cached apart from v1's (`.cache/fragments-inline-v2/`).

**Script.** `fragment_inline.py` SHA-256
`cdf55d2cfc76f064281365505411b840764502dcff201b80ac677e532abc311b`, `reimplement.py`
`955e99f3bc421bf5ff125569ca8cb817bb65005dd133990af391f6f7cd0a58be`, `llm.py`
`ed8e150e4223fd6b2cb508ac003ec78c8f899ca09f8dc15fe9207c28861cfba1`.

**Review**, as written for v1. Claude reads every kept case: the new function, its `purpose`
and the host file. A case is dropped, with a one-line reason in
`datasets/fragments-inline-v2.review.json` (rule 6), when any of these hold:

1. the function does nothing the host file plausibly needs (its purpose belongs to another
   module, or repeats what the host already does under another name);
2. the copied run plays no part in the function's work: its results are unused, or it sits
   beside the function's own statements without feeding them or taking from them;
3. the code would not run in the host: a name it uses is neither declared, imported nor in
   scope there (a type error alone does not drop a case, as in `fragments-v1`).

The user then spot-checks 10 kept cases drawn by seed (the effort's Q4) before the set is
frozen. A case the user drops is added to the review file and the set is rebuilt.

**Parts** (rule 7), drawn by seed after the review, the clean (`sub_blocks` = 0) and other
cases spread over the parts in proportion: `in_sample` 30 (S7 may read them when drafting p3),
`labels` 50 (S6's, never judged before they are labelled), `held_out` the rest, at least 60
(S5's, judged under p1).

**Rule.** Freeze the set when at least 140 cases are kept after the review. With 120 to 139,
`in_sample` and `labels` shrink to 20 and 40 and the set is still frozen. With fewer than 120,
do not freeze it, and take the next step to the user: no fallback is chosen in advance.

## Arms

None: one generation.

## Dataset snapshot

hono at the pinned commit (`experiments/target.py`); `fragments-inline-v2`.

## Config

The built-in `v0` config (`CONFIG_VERSION`), for F4 and the source roots.

## Metrics

Generation: 196 donors drawn, 196 answers, no failed call (about 7 minutes at 4 workers).

| | v2 | v1, for comparison |
|---|---|---|
| kept by the rules | 126 (51 with `sub_blocks` 0; 45 with `edited` 1 or more) | 80 |
| `short_run` | 37 | 92 |
| `whole_function` | 28 | 20 |
| `no_unit` | 2 | 2 |
| `mentions_donor` | 2 | 1 |
| `calls_donor` | 1 | 1 |

`short_run` runs by size: 0: 5, 1: 3, 2: 4, 3: 7, 4: 18. The prompt change moved most nested
copies into the function's body.

**Review.** Claude read all 126 cases and dropped 32, each with its reason in
`datasets/fragments-inline-v2.review.json`:

- criterion 1 (nothing the host plausibly needs): 26. Most combine the donor's logic with an
  unrelated host concern under an invented purpose (an `X-Auth-Quality` header in basic auth,
  Accept negotiation in CORS, bearer auth bundled into context storage);
- criterion 2 (the copied run feeds nothing): 2;
- criterion 3 (would not run in the host): 4, three with an import path that does not exist
  (found by resolving every added relative import at the pinned commit), one using a name
  neither declared nor imported.

Criterion 1 is a judgment: a stricter or looser reader would move some of the 26. The
borderline ones were kept.

Kept after the review: **94** (39 with `sub_blocks` 0). The user's spot-check did not run,
since the set falls short before it.

## Decision

Not frozen: 94 kept after the review, under the rule's 120. The 126 pre-review cases the
generator wrote were removed (rebuilt from the cache with no call). The next step goes to the
user, as the rule says.
