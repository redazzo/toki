
## Duplicate check (toki)

toki looks in a session's work for code that copies or re-writes code already in the
repository. It reports only: it changes nothing here, and nothing waits on it.

On every branch that changes code (more than comments), once the code is what you mean to
commit and before you propose the commit, start `toki check` from the repository root in the
background and go on with the rest of your review. It compares your work with the main
branch (add `--main <branch>` if it names the wrong one), takes a few minutes, longer the
first time, and exits 0 except on a bad command line. If `toki` is not installed, or its
first line says `failed` or `not checked`, say so in your report and go on. You may report
before it finishes: say that it is still running, and report its findings when it ends. If
a later fix adds a new function, run it again. Never commit, or treat the branch as blocked
or cleared, because of it.

When it prints findings, it prints after them how to decide and record each one: follow
those rules. If it prints findings and no rules, run `toki instructions --decide`; if that
fails, the installed toki is older than this section: say so. List every finding in your
report with your decision and its evidence, or "none", and change nothing because of a
finding without the user's yes.
