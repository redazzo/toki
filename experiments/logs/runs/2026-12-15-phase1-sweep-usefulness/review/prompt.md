# Judging sampled sweep groups (sweep usefulness experiment, question 3)

The user asked for this to be done by Claude Opus subagents instead of the user (2026-12-16).
Each group is judged by two independent passes (A and B), neither seeing the other's output.
Where they disagree, a third agent adjudicates.

## Your task

You judge every group in one batch file, `judge/<batch>.json`. `toki sweep` grouped code
units that it found to be copies or near-copies. Each item gives:

- the repository and its clone (a checkout at the swept commit; read files there only, and
  do not change anything);
- the group's members (file, symbol, inclusive line range);
- the pairs it lists, with their embedding cosines.

Read every member's code at its lines. Read some surrounding code as well, enough to know
what each piece does: its function, its callers, and the types it uses. Then answer the
following, exactly as the pre-registered entry defines it.

- **answer**
  - `right` when every pair the group lists joins code that repeats or re-writes the other.
    That means the same logic, either verbatim, or with names or literals changed, or
    rewritten to do the same thing. This holds whether or not the code is worth changing.
  - `partly` when some of its pairs do and others do not.
  - `wrong` when none does. For example: the shapes are alike but the jobs differ; only the
    syntax skeleton matches; or one member contains the other only as a call.
- **worth**
  - `yes` when consolidating the repeated code would be a change the user would accept. That
    means a sound reading of the code: the pieces implement the same rule, so that changing
    one and forgetting another would make the program wrong or inconsistent, and both sides
    could import shared code.
  - `no` otherwise. That covers boilerplate that never drifts (guards, error checks,
    skeletons), deliberate mirrors such as sync and async twins kept apart on purpose, test
    fixtures, and code where sharing would couple unrelated parts.
  - Give `worth` for `right` and `partly` groups. Use `null` for `wrong`.
- **evidence:** one or two sentences, with file:line, saying what the code does and why you
  answered as you did.
- **confidence:** `high`, `medium` or `low`.

Judge the code, not the cosine. A high cosine is not evidence that two pieces repeat each
other, and a comment is a claim to check, not evidence. Do not look up any later history of
the repository: judge the code as it is at the swept commit.

## Output

Write one JSON file, `judge/<pass>-<batch>.json`: a list with one object per item, in the
batch's order, `{"n", "group_id", "answer", "worth", "evidence", "confidence"}`. Return only a
short summary: the counts of right, partly and wrong; the counts of worth yes and no; and any
item you could not judge, with the reason.
