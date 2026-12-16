# The adjudicator's prompt (sweep usefulness experiment, question 3)

Added on 2026-12-17, after the PR review, from the session transcript: the prompt given to
the third agent on 2026-12-15T19:52Z, word for word except that each absolute path is cut
to the effort's working folder (`.scratchpad/2026-12-15-sweep-experiments/`, since
removed). Its `judge/prompt.md` is this folder's `prompt.md`, and its `judge/C-adjudicated.json`
is this folder's `C-adjudicated.json`. The third paragraph, the clarification on worth, was
given to this agent only, not to judges A and B (the entry's deviations); it bears on worth,
not on right, partly or wrong.

---

Read `.scratchpad/2026-12-15-sweep-experiments/judge/prompt.md` for the definitions of answer (right / partly / wrong) and worth (yes / no). Two independent judges disagreed on the 18 items in `.scratchpad/2026-12-15-sweep-experiments/judge/adjudicate.json`, either on answer or on worth. Each entry gives the item (the repository clone, the members with file and lines, and the pairs) and both judges' answers with their evidence.

For each item, read the members' code yourself in the clone, and decide the answer and the worth by the definitions. Do not just pick whichever judge sounds more convincing. You may agree with either judge or with neither.

One clarification on worth: a sync and async mirror is "no" when it is kept apart on purpose and has not drifted. If one side already has a change the other needed (a drift you can point to by file and line), the definition's test is met ("changing one and forgetting another would make the program wrong or inconsistent"), so answer "yes" when shared code could serve both sides.

Write `.scratchpad/2026-12-15-sweep-experiments/judge/C-adjudicated.json`: a list of `{"n", "group_id", "answer", "worth", "evidence", "confidence", "sided_with": "first"|"second"|"neither"}`. Change nothing else, and start no agents. Return the counts and, for each item, one line giving the answer and why.
