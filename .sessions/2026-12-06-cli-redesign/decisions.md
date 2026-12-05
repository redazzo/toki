# Decisions

Questions for the user. Ask each at the start of the session that needs it, record the answer
here with the date, and do not ask again.

Under autopilot, a question with no answer is not asked; its answer is marked `assumed`
(see `multi-session`, "Autopilot").

| ID | Session | Question (with recommendation) | Answer |
|---|---|---|---|
| D0a | S0 | Add a command for recording answers to findings? | Yes: `toki answer` (2026-12-06). |
| D0b | S0 | Include `toki setup` in this effort? | Yes (2026-12-06). |
| D0c | S0 | Keep backward compatibility? | No: toki is new (2026-12-06). |
| D0d | S0 | Where the working folder lives. | Committed, at `.sessions/2026-12-06-cli-redesign/`: the user asked to commit the plan and open a PR (2026-12-06). |
| D1 | S1 | Exit codes. Recommendation: the same for every command: 0 = ran (findings or none), 1 = could not do its job (a check that failed open, a sweep whose judge calls all failed), 2 = bad command line or config. Fail open (N6) holds because `instructions.md` tells a session to carry on whatever the code. Today `check` and `review` always exit 0. | — |
| D2 | S1 | Version policy for a repository's `.toki/config.toml`. Recommendation: with `extends` and no `version`, it may set only keys that change neither the index, the judge nor the verdict cache (e.g. `source_roots`, `judge_backend`, time and judge-call budgets; the list fixed in S5); setting any other key requires its own `version`, and the error says so. Alternative: derive the version from a hash of the overrides. | — |
| D3 | S1 | Store schema. Recommendation: drop in-place upgrades; refuse any other schema version with "delete <path>; this loses the cached verdicts and vectors, which are rebuilt on the next run". | — |
| D4 | S1 | Build key. Recommendation: add the embedder's identity (model name) and an index-format number to `(commit, config version)`, not toki's version (that would reindex on every upgrade). | — |
| D5 | S1 | Module names. Recommendation: `review.py` → `porcelain.py` (everyday commands' order of steps); `adapters/review_home.py` → `adapters/home.py`. | — |
| D6 | S4 | Old run folders and data under `~/.local/share/toki`. Recommendation: no migration; a store of the old schema is refused (D3); old run folders are left alone and `history` skips ones it cannot read, counting them in one line. | — |
| D7 | S10 | What `toki setup` writes into the repository. Recommendation: `.toki/config.toml` and an appended section in `CLAUDE.md` or `AGENTS.md` (whichever exists, asking if both or neither), each only after a yes; `--yes` for scripts; never commits. | — |
| D8 | S8 | `toki answer` shape. Recommendation: `toki answer <finding-id> right|wrong [--changed] [--note TEXT] [--by user|agent] [--run RUN]`, the latest run by default; `--planted` kept for trials. | — |
| D9 | S6 | Text when stdout is not a terminal. Recommendation: text always unless `--json` (predictable for people piping to `less`); colour and progress only on a terminal. | — |
| D10 | S1 | Home location. Recommendation: `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`; `--home` and `TOKI_HOME` override; refuse a home inside a git working tree (backlog :448). | — |
