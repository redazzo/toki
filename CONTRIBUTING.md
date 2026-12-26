# Contributing to toki

Thank you for helping. Bug reports, questions and pull requests are all welcome.

## Report a problem

Open an [issue](https://github.com/redazzo/toki/issues). It helps to give:

- the output of `toki --version` and `toki status`;
- the command you ran and what it printed;
- what you expected instead.

Findings quote source code, so leave out anything from a private repository. For a wrong
or missing finding, a small public example that shows it is the most useful thing.

For a security problem, see [SECURITY.md](./SECURITY.md) and do not put its details in a
public issue.

## Change the code or docs

You need Python 3.12 or later, [uv](https://docs.astral.sh/uv/), git, Node.js (the docs
linter runs on it) and a POSIX system (not Windows).

```bash
git clone https://github.com/redazzo/toki && cd toki
uv sync                                  # dependencies into .venv, about 5.5 GB on Linux
git config core.hooksPath .githooks      # the pre-commit hook runs the fast checks
scripts/check                            # the one gate: lint, format, types, boundaries, docs, tests
```

Then:

1. Cut a branch from `main`, named `feat/`, `fix/`, `refactor/`, `perf/`, `docs/`, `test/`
   or `chore/` and a short slug.
2. Make one change per branch. About 400 changed lines is the most a reviewer reads well.
3. Follow the design in [the architecture reference](./docs/reference/architecture.md):
   a stage imports only `model/` and `ports/`, and all I/O sits in `adapters/`.
   `scripts/check` enforces these boundaries.
4. Update the doc that owns what you change, in the same branch. The "Owns" table in
   [docs/README.md](./docs/README.md) names it.
5. Run `scripts/check` until every line says `PASS`. CI runs the same script.
6. Write commits as [Conventional Commits](https://www.conventionalcommits.org/)
   (`type(scope): summary`) and open a pull request against `main`.

Some things to know before a larger change:

- **Decisions.** The accepted ADRs in [docs/decisions/](./docs/decisions/README.md) are
  part of the design. A change that needs a different decision starts with an issue, and
  then a new ADR.
- **Experiments.** A default in a shipped config traces back to a logged experiment
  ([experiments/](./experiments/README.md)). A change to one needs its own.
- **Records and experiment logs** are history: they are not edited.
- **Coding agents.** The repository is developed with Claude Code, and
  [CLAUDE.md](./CLAUDE.md) holds the rules an agent follows here. They are a good guide
  for a person too.

By contributing you agree that your work is released under the [MIT License](./LICENSE).
