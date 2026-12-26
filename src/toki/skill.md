---
name: toki-check
description: Run toki's duplicate check and decide what it finds. Use on every branch that changes code (more than comments), once the code is what you mean to commit and before you propose the commit.
---

# toki check

toki looks in this branch's work for code that copies or re-writes code already in the
repository. It reports only: it changes nothing, and nothing waits on it.

1. From the repository root, start `toki check` in the background and go on with the rest
   of your review. It compares your work with the main branch, which its `compared with`
   line names: if that is the wrong branch, run it again with `--main <branch>`. It takes a
   few minutes when it must first make an index of the commit your work is compared with,
   and less than a minute once that index is made. If `toki` is not installed, or exits 2,
   or prints a line that starts `toki check: failed` or `toki check: not checked`, say so
   in your report and go on. You may report before it finishes: say that it is still
   running, and report its findings when it ends. If a later fix adds a new function, run
   it again.
2. When it prints findings, it prints after them how to decide and record each one: follow
   those rules. If it prints findings and no rules, run `toki instructions --decide`; if
   that fails, the installed toki is older than this skill: say so.
3. Record your decision on each finding with `toki answer`, as those rules say.
4. What to do about each finding, a code change included, is your decision; the user need
   not review them. Report what you changed because of a finding, what you would change, and
   how many you kept, or "none".
5. Never commit, or treat the branch as blocked or cleared, because of the check.
