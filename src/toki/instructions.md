
## Duplicate check (toki)

toki looks in a session's work for code that copies or re-writes code already in the
repository. It reports only: it changes nothing here, and nothing waits on it.

**When.** On every branch that changes code (more than comments), once the code is what you
mean to commit and before you propose the commit. Start this from the repository root in the
background, and go on with the rest of your review:

```bash
toki check
```

It finds the main branch from `origin/HEAD`, else `main` or `master`; if that is not this
repository's main branch, add `--main <branch>`. It checks committed,
uncommitted and untracked work against the main branch, takes a few minutes, and always exits
0 except on a bad command line. It builds the main branch's index first when it has none,
which can take longer the first time. If `toki` is not installed, or its first line says `failed` or
`not checked`, say so in your report and go on. You may report before it finishes: say that it
is still running, and report its findings when it ends. If a later fix adds a new function,
run it again under the same rule. Never commit, or treat the branch as blocked or cleared,
because of it.

**Decide each finding it prints.** Look at the repository and choose reuse (call the existing
code), extract (move one implementation somewhere both can use) or keep both. Keep both is
the default. toki's judge saw only the two pieces of code, so its verdict and reasoning are
hints, and its `scope` is unreliable: ignore it. A `proof:` line is a fact, not the judge's
opinion: it proves that the run it names was copied, not that sharing is right, so the rules
below still decide. Match line numbers refer to the base commit, and `new` ones to the tree
when the run started.

- Recommend reuse or extract only when both hold, with evidence (file and line): (1) the two
  pieces implement the same rule or behaviour, so that changing one and forgetting the other
  would make the program wrong or inconsistent; name that failure; and (2) both sides can
  import the shared code, and you say what would change. Saving lines, tidiness, or having
  many small copies is not enough.
- Keep both otherwise, with evidence (file and line): what differs, what is already shared,
  that the common part is boilerplate (a guard, an error check, a request wrapper, a handler
  skeleton), or what stops sharing. "They are separate parts" is not enough.
- Judge the pair in the finding. Do not widen it to other copies or propose extracting a
  smaller part of it.
- A comment in the code is a claim to check, not evidence.
- Say what you could not verify.

**Report and record.** List every finding in your report with the decision and its evidence,
or "none", and ask the user whether each is right: it names code that really is a copy or a
re-write, whether or not it is worth changing. Change nothing because of a finding without
the user's yes. Write your decision and evidence into `answers.json` in the latest run that
printed the finding (each run prints its path), under `llm`. Under `user`, write only what
the user said, as the run's last line asks: their `decision` and `note` in their words,
`right` from their answer, `led_to_change` from their yes or no to a change, and `planted`
only if they say the copy was a test. Leave `null` what they have not answered.
`toki history` counts the answers. Runs quote this repository's code and are saved
outside it: never copy a run, or text from one, into a repository.

**Where it may run.** toki's judge sends the pairs of code it compares to Anthropic, through
the `claude` CLI or the API. That is cleared only for a repository a Claude coding agent
works on, under the terms accepted for the account in use. toki cannot check either
condition. Whoever runs it by hand on any other repository must first decide, themselves,
that the code may go to Anthropic under that account.
