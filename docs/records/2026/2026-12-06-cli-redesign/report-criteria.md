---
kind: record
date: 2026-12-06
status: historical
---

# Acceptance criteria: how each was met (S11b)

Kept as written at S11b, from the effort's working folder; the
[record](./README.md) says what came after. The questions at the end were answered at the pull
request's review: the stub kept, `v0.2.0` tagged at the merge, and the message review still
owed.

- **A1** — `test_cli::test_check_without_an_index_builds_the_base_first` and `test_check.py`; manual check in S4a (first `toki check` on a throwaway repository built the base and printed a finding in 11 s, exit 0; model already cached). Met.
- **A2** — `test_sweep_pipeline::test_sweep_reuses_the_build_a_check_made_and_builds_one_otherwise`. Met.
- **A3** — `test_home::test_the_default_home_is_toki_home_then_xdg_then_local_share`, `test_home_for_takes_the_flag_first`; `test_cli::test_no_command_takes_a_data_directory_or_a_repository_argument`. Met.
- **A4** — `test_sweep_pipeline::test_two_first_builds_of_one_key_at_once_build_once`; the shared/exclusive/`try_locked` tests in `test_home.py`; `test_pipeline::test_pruning_spares_a_build_being_published`; `test_check::test_two_runs_at_once_both_finish`. Met.
- **A5** — the main-branch tests in `test_check.py` (origin/HEAD; main, else master; local before origin; origin only; none found names `--main`). Met.
- **A6** — `test_repo_config::test_the_repository_config_is_found_without_config_and_applied`, `test_a_bad_config_file_names_the_file_the_key_and_what_is_accepted`. Met.
- **A7** — `test_cli::test_each_command_prints_text_or_one_json_document`, `test_a_failure_with_json_is_one_document_too`; the answer, status and setup tests. Met.
- **A8** — `test_cli::test_progress_shows_on_a_terminal_and_a_first_build_says_so_anywhere`; manual check in S6 under `script`. Met (the plain build line also prints with `--json`, per D9; the judge step was seen only in tests).
- **A9** — `test_messages.py`. Test half met; the user's review of `messages.md` is still owed.
- **A10** — the exit-code and help tests in `test_cli.py`; the check, status and answer tests. Met (D18: a refused home exits 2, for `check` too; a wrong `-C` exits 1, noted in the backlog).
- **A11** — `test_answer.py`, `test_history.py`, `test_check::test_history_counts_a_real_runs_recorded_answer_and_checks_nothing`. Met (D8 assumed).
- **A12** — `test_status.py`, with fakes and no model call. Met.
- **A13** — `test_setup.py`; manual checks in S10. Met.
- **A14** — `test_store::test_a_store_of_another_schema_is_refused_and_left_as_it_was`; the store test in `test_status.py`. Met.
- **A15** — `test_cli::test_toki_alone_prints_a_start_guide_and_exits_0`, `test_help_lists_exit_codes_and_examples_and_no_adr`; the start-guide and help test in `test_messages.py`. Met.
- **A16** — Met as intended, not literally. The grep finds three kinds of hit:
  - `running-an-experiment.md`: `--data` is the experiment runner's own option (experiments are outside the CLI).
  - `architecture.md` and `diff-check-pipeline.md`: the hidden `review` stub (excluded while it stays, D14).
  - `upgrading-toki.md`: names the removed commands only to map each to its replacement, the same exception A16 makes for the stub. Removing it would lose the only old-to-new map.

## Questions for the user

1. **D14** — keep the hidden `review` stub? Recommendation: keep it until the trial repository's instructions are replaced and one tagged release has shipped with it.
2. **Version tag** — the redesign changes every command, the store schema (now 7) and the build key. Recommendation: bump to 0.2.0 and tag v0.2.0 after the merge.
3. **A9** — review `messages.md`.
