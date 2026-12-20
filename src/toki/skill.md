---
name: toki-check
description: Run toki's duplicate check and decide what it finds. Use on every branch that changes code (more than comments), once the code is what you mean to commit and before you propose the commit.
---

# toki check

toki looks in this branch's work for code that copies or re-writes code already in the
repository. It reports only: it changes nothing, and nothing waits on it.

1. From the repository root, start `toki check` in the background and go on with the rest
   of your review. If `toki` is not installed, or its first line says `failed` or
   `not checked`, say so in your report and go on. If a later fix adds a new function, run
   it again.
2. When it prints findings, it prints after them how to decide and record each one: follow
   those rules. If it prints findings and no rules, run `toki instructions --decide`.
3. Record your decision on each finding with `toki answer`, as those rules say.
4. List every finding in your report with your decision and its evidence, or "none", and
   ask the user whether each is right.
5. Change nothing because of a finding without the user's yes. Never commit, or treat the
   branch as blocked or cleared, because of the check.
