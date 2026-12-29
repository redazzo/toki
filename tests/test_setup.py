"""`toki setup` (A13): real git in a temporary repository; the embedder's readiness
faked, as in `test_status`, so its closing checks load no model and call nothing."""

import io
import json
import re
import sys
import textwrap
import tomllib
from pathlib import Path
from typing import Any

import pytest
from fixtures import CliRepo
from test_sweep_model import group

from toki import cli, pipeline
from toki.adapters import files, home
from toki.adapters.sweep_file import parse_sweep_file
from toki.model.sweep import GroupLayer, SweepResult, roll_up

SECTION = files.INSTRUCTIONS_HEADING
CHECK_SKILL, TOKI_SKILL = str(files.CHECK_SKILL_FILE), str(files.TOKI_SKILL_FILE)
SKILL_TEXTS = {str(name): files.skill_text(name) for name in files.SKILL_FILES}
SKILLS = tuple(SKILL_TEXTS)


class Repo(CliRepo):
    def __init__(self, tmp: Path) -> None:
        sources = {
            "src/cart/total.ts": "export const total = 1;\n",
            "packages/api/index.ts": "export const api = 1;\n",
            "node_modules/x/lib/y.ts": "export const y = 1;\n",  # excluded
            "tests/fixtures/lib/z.ts": "export const z = 1;\n",  # not at the top
        }
        super().__init__(tmp, sources)

    def setup(self, *extra: str) -> int:
        return self.toki("setup", *extra)

    def document(self, capsys: pytest.CaptureFixture[str], *extra: str) -> tuple[int, Any]:
        return self.document_of(capsys, "setup", *extra)

    def text(self, name: str) -> str:
        return (self.fx.root / name).read_text()

    def changed(self) -> list[str]:
        """The files changed or added since the last commit, so nothing else was written."""
        listed = self.fx._git("ls-files", "--modified", "--others", "--exclude-standard")
        return sorted(listed.splitlines())


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None) -> Repo:
    monkeypatch.setattr(pipeline, "embedder_readiness", lambda config: (True, None))
    return Repo(tmp_path)


def _terminal(monkeypatch: pytest.MonkeyPatch, *answers: str) -> io.StringIO:
    """Make stdin and stderr terminals, with `answers` typed in turn; return stderr."""
    monkeypatch.setattr(cli, "_is_terminal", lambda stream: True)
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{a}\n" for a in answers)))
    err = io.StringIO()
    monkeypatch.setattr(sys, "stderr", err)
    return err


def test_with_the_cpu_only_torch_setup_extends_the_cpu_config_unless_one_is_named(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "torch_is_cpu_only", lambda: True)
    assert repo.setup() == 0
    out = capsys.readouterr().out
    assert 'extends = "v6-cpu"' in out
    # ADR-0048, decision 3: the file says what committing it means for everyone else.
    assert "Everyone who uses this repository runs under it" in out
    assert repo.setup("--config", "v6") == 0
    out = capsys.readouterr().out
    assert 'extends = "v6"' in out and "Everyone who uses this repository" not in out


def test_with_no_terminal_and_no_yes_it_prints_what_it_would_write_and_writes_nothing(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    assert repo.setup() == 0
    out = capsys.readouterr().out
    assert out.startswith("toki setup: wrote nothing, as no one could be asked")
    assert "toki setup --yes" in out.splitlines()[0]
    assert 'extends = "v6"' in out and SECTION in out and "\ntoki status:" in out
    assert "uses the judge" not in " ".join(out.split())  # ADR-0035: no judge line
    assert repo.changed() == []

    code, document = repo.document(capsys)
    assert code == 0 and document["status"] == "not_written"
    assert document["main_branch"] == "main"
    assert document["source_roots"] == ["src", "packages"]
    assert "judge_sends_code_to" not in document
    assert [(f["path"], f["action"], f["written"]) for f in document["files"]] == [
        (".toki/config.toml", "create", False),
        ("CLAUDE.md", "create", False),
        (CHECK_SKILL, "create", False),
        (TOKI_SKILL, "create", False),
    ]
    assert {f["path"]: f["text"] for f in document["files"][2:]} == SKILL_TEXTS
    assert document["checks"]["status"] == "ok"
    assert repo.changed() == []


def test_yes_writes_the_config_and_instructions_and_a_second_run_writes_nothing(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write("AGENTS.md", "# Agents\n\nBe kind.\n")
    repo.fx.commit("agents")
    code, document = repo.document(capsys, "--yes")
    assert code == 0 and document["status"] == "ok"
    # ADR-0045 d4: with AGENTS.md, no skill is offered.
    assert [f["path"] for f in document["files"] if f["written"]] == [
        ".toki/config.toml",
        "AGENTS.md",
    ]
    config = repo.text(".toki/config.toml")
    assert 'extends = "v6"\nsource_roots = ["src", "packages"]\n' in config
    agents = repo.text("AGENTS.md")
    assert agents.startswith("# Agents\n\nBe kind.\n\n" + SECTION)
    assert agents.endswith(files.instructions_text().strip("\n") + "\n")
    # The closing checks read the file it wrote.
    assert document["checks"]["items"]["config"]["found"].startswith("v6, from the repository's")
    assert repo.changed() == [".toki/config.toml", "AGENTS.md"]
    assert repo.fx._git("rev-parse", "HEAD") != repo.base  # the agents commit, none of setup's
    assert repo.fx._git("log", "--format=%s", "-1") == "agents"

    code, document = repo.document(capsys, "--yes")
    assert code == 0
    assert [(f["action"], f["written"]) for f in document["files"]] == [
        ("kept", False),
        ("unchanged", False),
    ]
    assert repo.text("AGENTS.md") == agents and repo.text("AGENTS.md").count(SECTION) == 1
    assert repo.setup("--yes") == 0
    assert capsys.readouterr().out.startswith("toki setup: nothing to write")


def test_the_config_holds_the_keys_of_a_hosted_service_as_comments_to_fill_in(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A toki installed without a local model's packages needs them (ADR-0047). As comments
    they set nothing; with the `# ` off and the values filled in, toki accepts the file."""
    code, _ = repo.document(capsys, "--yes")
    assert code == 0
    config = repo.text(".toki/config.toml")
    assert tomllib.loads(config) == {"extends": "v6", "source_roots": ["src", "packages"]}
    filled = re.sub(r"(?m)^# (?=\w+ = )", "", config)
    assert list(tomllib.loads(filled)) == [
        "extends",
        "source_roots",
        "version",
        "embedding_url",
        "embedding_model",
        "embedding_key_env",
        "embedding_instruction",
    ]
    filled = filled.replace(
        'embedding_url = ""', 'embedding_url = "https://e.example/v1/embeddings"'
    )
    filled = filled.replace('embedding_model = ""', 'embedding_model = "some-embedder"')
    (repo.fx.root / ".toki/config.toml").write_text(filled)
    loaded = files.repository_config(repo.fx.root)
    assert loaded is not None and loaded.config.hosted_embedder
    assert loaded.config.version == "v6-hosted"


def test_a_config_that_sets_no_instruction_offers_no_key_to_empty_it() -> None:
    assert "embedding_instruction" not in files.repository_config_text("v2", ["src"])
    assert "embedding_instruction" in files.repository_config_text("v6", ["src"])


def test_the_main_branch_table_comes_after_the_commented_keys() -> None:
    """A key under `[repository]` would be the table's, so the keys stay above it."""
    text = files.repository_config_text("v6", ["src"], "trunk")
    assert text.index("# embedding_url") < text.index("[repository]")
    filled = tomllib.loads(re.sub(r"(?m)^# (?=\w+ = )", "", text))
    assert filled["repository"] == {"main": "trunk"} and "embedding_url" in filled


def test_an_old_toki_section_is_replaced_in_place(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    old = (
        "# Project\n\n"
        f"{SECTION}\n\nRun `toki review` and edit answers.json.\n\n"
        "```bash\n## not a heading inside a fence\ntoki review\n```\n\n"
        "### Its own subsection\n\nstill toki's\n\n"
        "## Testing\n\nRun the tests.\n"
    )
    repo.fx.write("CLAUDE.md", old)
    assert repo.setup("--yes", "--json") == 0
    assert json.loads(capsys.readouterr().out)["files"][1]["action"] == "replace"
    new = repo.text("CLAUDE.md")
    assert new.count(SECTION) == 1
    assert "toki review" not in new and "still toki's" not in new
    assert new.startswith(f"# Project\n\n{SECTION}\n")
    assert new.endswith("\n\n## Testing\n\nRun the tests.\n")


def test_on_a_terminal_it_asks_before_each_file(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo.fx.write("CLAUDE.md", "# Project\n")
    err = _terminal(monkeypatch, "y", "n", "y", "n")
    assert repo.setup() == 0
    asked = err.getvalue()
    assert "Create .toki/config.toml? [y/N]" in asked and 'extends = "v6"' in asked
    assert "would add this section at the end of CLAUDE.md:" in asked and SECTION in asked
    assert "Add the toki section to CLAUDE.md? [y/N]" in asked
    assert f"Create {CHECK_SKILL}? [y/N]" in asked and "name: toki-check\n" in asked
    assert f"Create {TOKI_SKILL}? [y/N]" in asked and "name: toki\n" in asked
    out = capsys.readouterr().out
    assert out.startswith(f"toki setup: wrote .toki/config.toml and {CHECK_SKILL}\n")
    assert f"{TOKI_SKILL}: not created, as you said no" in out
    assert "CLAUDE.md: left as it was, as you said no" in out
    assert f"  next: commit .toki/config.toml and {CHECK_SKILL}, so every clone" in out
    assert (repo.fx.root / ".toki/config.toml").exists()
    assert repo.text("CLAUDE.md") == "# Project\n"
    assert repo.text(CHECK_SKILL) == SKILL_TEXTS[CHECK_SKILL]
    assert not (repo.fx.root / TOKI_SKILL).exists()


def test_with_both_or_neither_file_it_asks_which_and_writing_it_gets_its_own_yes(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0045 d4: the file question only picks the file."""
    err = _terminal(monkeypatch, "2", "n", "n")  # AGENTS.md; no config; no AGENTS.md
    assert repo.setup() == 0
    asked = err.getvalue()
    assert "Which file gets it? [1 CLAUDE.md, 2 AGENTS.md, N neither]" in asked
    assert "Create AGENTS.md? [y/N]" in asked
    assert repo.changed() == []
    out = capsys.readouterr().out
    assert out.startswith("toki setup: wrote nothing, as you said no")
    assert "AGENTS.md: not created, as you said no" in out
    for skill in SKILLS:
        assert f"{skill}: not offered, as the toki section goes in AGENTS.md" in out


def test_naming_a_file_whose_section_is_replaced_asks_to_replace_it(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """F43: both files hold a toki section, so it asks which; the write then asks to replace
    the section there, and says that edits made to it go."""
    repo.fx.write("CLAUDE.md", f"# Claude\n\n{SECTION}\n\nmy own edit\n")
    repo.fx.write("AGENTS.md", f"# Agents\n\n{SECTION}\n\nstale words\n")
    err = _terminal(monkeypatch, "claude.md", "n", "y", "n")
    assert repo.setup() == 0
    asked = err.getvalue()
    assert "would replace the toki section of CLAUDE.md, and any edits made to it, with:" in asked
    assert "Replace the toki section of CLAUDE.md? [y/N]" in asked
    assert "my own edit" not in repo.text("CLAUDE.md")
    assert repo.text("AGENTS.md").endswith("stale words\n")
    capsys.readouterr()


def test_with_both_files_the_one_holding_a_section_is_used_and_no_one_is_asked(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """D3: with both files, the one that holds a toki section settles it."""
    repo.fx.write("CLAUDE.md", "# Claude\n")
    repo.fx.write("AGENTS.md", f"# Agents\n\n{SECTION}\n\nstale words\n")

    def asked() -> None:
        raise AssertionError("asked which file, though one holds the section")

    monkeypatch.setattr(cli, "_which_instruction_file", asked)
    _terminal(monkeypatch, "n", "y")  # no config; yes to the replacement
    assert repo.setup() == 0
    agents = repo.text("AGENTS.md")
    assert agents.count(SECTION) == 1 and "stale words" not in agents
    assert repo.text("CLAUDE.md") == "# Claude\n"
    capsys.readouterr()


def test_an_answer_it_does_not_take_is_said_so_and_asked_again(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """F22, F48: both kinds of question say which answers they take, and ask again."""
    err = _terminal(monkeypatch, "3", "1", "sure", "Y", "", "no")
    assert repo.setup() == 0
    asked = err.getvalue()
    assert "toki setup: answer 1 for CLAUDE.md, 2 for AGENTS.md, or n for neither" in asked
    assert "toki setup: answer y or n (a blank answer is n)" in asked
    assert asked.count("Which file gets it?") == 2 and asked.count("Create .toki/config") == 2
    assert repo.changed() == [".toki/config.toml"]  # "Y" was a yes; "" and "no" were not
    out = capsys.readouterr().out
    assert "CLAUDE.md: not created, as you said no" in out
    for skill in SKILLS:
        assert f"{skill}: not created, as you said no" in out


@pytest.mark.parametrize("answers", [(), ("", "")])
def test_a_blank_answer_or_the_end_of_input_writes_nothing(
    repo: Repo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    answers: tuple[str, ...],
) -> None:
    err = _terminal(monkeypatch, *answers)
    assert repo.setup() == 0
    assert "Which file gets it?" in err.getvalue()
    assert repo.changed() == []
    out = capsys.readouterr().out
    assert out.startswith("toki setup: wrote nothing, as you said no")
    # F47: what it left out has its line.
    assert "CLAUDE.md or AGENTS.md: no toki section written, as you named neither file" in out
    for skill in SKILLS:
        assert f"{skill}: not offered, as no file holds the toki section" in out
    assert "next:" not in out


def test_a_refused_home_writes_nothing(
    repo: Repo, capsys: pytest.CaptureFixture[str], toki_checkout: Path
) -> None:
    inside = toki_checkout / ".home"
    code = cli.main(["setup", "-C", str(repo.fx.root), "--home", str(inside), "--yes"])
    assert code == 2
    assert "bad home" in capsys.readouterr().err
    assert repo.changed() == []


def test_repository_file_exists_is_true_for_a_file_only(tmp_path: Path) -> None:
    (tmp_path / "CLAUDE.md").write_text("# A\n")
    (tmp_path / "AGENTS.md").mkdir()
    assert files.repository_file_exists(tmp_path, "CLAUDE.md")
    assert not files.repository_file_exists(tmp_path, "AGENTS.md")
    assert not files.repository_file_exists(tmp_path, ".toki/config.toml")


def test_unasked_with_both_files_it_picks_the_one_holding_a_toki_section(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write("CLAUDE.md", "# Claude\n")
    repo.fx.write("AGENTS.md", f"# Agents\n\n{SECTION}\n\nan old section\n")
    assert repo.setup("--yes") == 0
    assert repo.text("CLAUDE.md") == "# Claude\n"
    assert repo.text("AGENTS.md").count(SECTION) == 1 and "an old" not in repo.text("AGENTS.md")
    assert repo.setup("--yes", "--instructions", "CLAUDE.md") == 0
    assert SECTION in repo.text("CLAUDE.md")
    capsys.readouterr()


def test_config_names_the_shipped_config_it_extends_and_a_file_is_refused(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    assert repo.setup("--yes", "--config", "v1") == 0
    assert 'extends = "v1"' in repo.text(".toki/config.toml")
    capsys.readouterr()
    assert repo.setup("--yes", "--config", "./mine.toml") == 2
    assert "leave --config out" in capsys.readouterr().err


def test_a_source_folder_needs_a_file_toki_parses(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write("lib/notes.md", "# Notes\n")  # nothing toki parses
    repo.fx.write("app/main.py", "def main():\n    pass\n")  # Python counts
    repo.fx.commit("more folders")
    code, document = repo.document(capsys)
    assert code == 0 and document["source_roots"] == ["src", "app", "packages"]


def test_an_existing_config_is_kept_and_a_bad_one_is_reported_by_the_checks(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write(".toki/config.toml", 'extends = "v2"\nembedding_threshold = 0.5\n')
    code, document = repo.document(capsys, "--yes")
    assert code == 2  # a bad config, as `toki status` exits
    assert document["files"][0]["action"] == "kept"
    assert repo.text(".toki/config.toml").endswith("embedding_threshold = 0.5\n")
    assert document["checks"]["items"]["config"]["problem"] is not None


def test_status_names_setup_where_the_repository_has_no_config_of_its_own(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    _, status = repo.document_of(capsys, "status")
    found = status["items"]["config"]["found"]
    assert found.endswith("has no .toki/config.toml of its own, which toki setup writes")


def test_an_old_long_section_is_replaced_by_the_short_one(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """ADR-0045 d4: a section that held the decision rules gives way to the short one, in
    place, and no second section is added."""
    long = f"{SECTION}\n\nRun `toki check`.\n\n{files.decision_rules_text()}"
    repo.fx.write("CLAUDE.md", f"# Project\n\n{long}\n## Testing\n\nRun the tests.\n")
    assert repo.setup("--yes", "--json") == 0
    assert json.loads(capsys.readouterr().out)["files"][1]["action"] == "replace"
    section = files.instructions_text().strip("\n")
    assert repo.text("CLAUDE.md") == f"# Project\n\n{section}\n\n## Testing\n\nRun the tests.\n"


def test_with_instructions_adds_one_section_to_any_text() -> None:
    section = files.instructions_text().strip("\n")
    assert files.with_instructions(None) == (section + "\n", False)
    assert files.with_instructions("") == (section + "\n", False)
    assert files.with_instructions("# A\n\n\n") == (f"# A\n\n\n{section}\n", False)  # kept
    assert files.with_instructions("# A") == (f"# A\n\n{section}\n", False)
    once, replaced = files.with_instructions("# A\n")
    assert not replaced
    assert files.with_instructions(once) == (once, True)


def test_main_given_to_setup_is_saved_and_later_commands_find_it(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx._git("branch", "-m", "main", "work")
    code, document = repo.document(capsys, "--yes", "--main", "work")
    assert code == 0 and document["main_branch"] == "work"
    assert repo.text(".toki/config.toml").endswith('[repository]\nmain = "work"\n')
    assert files.read_config_file(repo.fx.root / ".toki" / "config.toml").overrides == {
        "source_roots": ["src", "packages"]
    }
    # The closing checks look without --main, as a later command does.
    assert document["checks"]["items"]["main_branch"]["found"].startswith("work; ")
    code, status = repo.document_of(capsys, "status")
    assert code == 0
    assert status["items"]["main_branch"]["found"].startswith("work; ")


def test_a_main_naming_no_branch_writes_nothing_and_exits_2(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The walk-through (F31's last part): `--main` with a typo was saved in the new config,
    which a later `setup --main` keeps, so only an edit by hand fixed it."""
    code, document = repo.document(capsys, "--yes", "--main", "mian")
    assert (code, document["status"]) == (2, "bad_command_line")
    assert document["error"] == (
        "toki setup: no branch 'mian', locally or on origin, so it wrote nothing; give --main a"
        " branch that exists, or leave --main out to find the main branch"
    )
    assert repo.changed() == []


def test_a_main_naming_no_branch_is_refused_before_any_question(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no instruction file, setup asks which to write: a `--main` typo is refused
    first, so no answer is asked for and then thrown away."""
    err = _terminal(monkeypatch)  # nothing typed: a question would find no answer
    assert repo.setup("--main", "mian") == 2
    assert "no branch 'mian'" in err.getvalue()
    assert "?" not in err.getvalue()
    assert repo.changed() == []


def test_a_main_naming_no_branch_is_not_taken_for_a_repository_with_no_commit_when_git_fails(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only a repository git says has no commit yet saves a `--main` it knows no branch of;
    git failing otherwise stops setup with git's words, and nothing is written."""

    def fails(root: Path) -> bool:
        raise home.StepError("git", "git could not read the repository (git rev-parse: boom)")

    monkeypatch.setattr(home, "has_commit", fails)
    code, document = repo.document(capsys, "--yes", "--main", "mian")
    assert (code, document["status"]) == (1, "failed")
    assert document["error"].startswith("toki setup: git could not read the repository")
    assert repo.changed() == []


def test_a_main_branch_found_without_main_is_not_saved(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    assert repo.setup("--yes") == 0
    assert "[repository]" not in repo.text(".toki/config.toml")


@pytest.mark.parametrize("named", ["AGENTS.md", None])
def test_an_instruction_file_linked_to_the_other_is_written_through_the_link(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, named: str | None
) -> None:
    repo.fx.write("CLAUDE.md", "# Project\n")
    (repo.fx.root / "AGENTS.md").symlink_to("CLAUDE.md")
    repo.fx.commit("instructions")
    extra = ["--instructions", named] if named else []
    _terminal(monkeypatch, "y", "y")  # yes to the config, yes to the instruction file

    def asked() -> None:
        raise AssertionError("asked which file, though both names are one file")

    monkeypatch.setattr(cli, "_which_instruction_file", asked)
    assert repo.setup(*extra) == 0
    assert (repo.fx.root / "AGENTS.md").is_symlink()
    assert repo.text("CLAUDE.md").startswith("# Project\n\n" + SECTION)
    assert repo.text("CLAUDE.md").count(SECTION) == 1


def test_with_claude_md_it_writes_the_skills_and_a_second_run_finds_it_current(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """ADR-0045 d4: the skills come with CLAUDE.md, written with --yes."""
    repo.fx.write("CLAUDE.md", "# Project\n")
    repo.fx.commit("claude")
    assert repo.setup("--yes") == 0
    out = capsys.readouterr().out
    assert out.startswith(
        f"toki setup: wrote .toki/config.toml, CLAUDE.md, {CHECK_SKILL} and {TOKI_SKILL}\n"
    )
    assert {name: repo.text(name) for name in SKILLS} == SKILL_TEXTS
    assert repo.changed() == [
        ".claude/skills/toki-check/SKILL.md",
        ".claude/skills/toki/SKILL.md",
        ".toki/config.toml",
        "CLAUDE.md",
    ]

    code, document = repo.document(capsys, "--yes")
    assert code == 0
    assert [(f["path"], f["action"], f["written"]) for f in document["files"]] == [
        (".toki/config.toml", "kept", False),
        ("CLAUDE.md", "unchanged", False),
        (CHECK_SKILL, "current", False),
        (TOKI_SKILL, "current", False),
    ]
    assert repo.setup("--yes") == 0
    out = capsys.readouterr().out
    assert out.startswith("toki setup: nothing to write")
    for skill in SKILLS:
        assert f"{skill}: already the current one" in out


@pytest.mark.parametrize("skill", SKILLS)
def test_any_other_text_at_a_skill_path_is_replaced_whole(
    repo: Repo, capsys: pytest.CaptureFixture[str], skill: str
) -> None:
    repo.fx.write("CLAUDE.md", f"# Project\n\n{files.instructions_text()}")
    repo.fx.write(skill, "---\nname: older\n---\n\nAn older skill.\n")
    code, document = repo.document(capsys, "--yes")
    assert code == 0
    assert [(f["path"], f["action"], f["written"]) for f in document["files"][1:]] == [
        ("CLAUDE.md", "unchanged", False),
        *((name, "rewrite" if name == skill else "create", True) for name in SKILLS),
    ]
    assert {name: repo.text(name) for name in SKILLS} == SKILL_TEXTS
    assert repo.setup("--instructions", "CLAUDE.md") == 0  # unasked: it says what it did
    assert f"{skill}: already the current one" in capsys.readouterr().out


def test_a_skill_that_is_not_utf8_is_replaced(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write("CLAUDE.md", "# Project\n")
    (repo.fx.root / CHECK_SKILL).parent.mkdir(parents=True)
    (repo.fx.root / CHECK_SKILL).write_bytes(b"\xff\xfe not text\n")
    code, document = repo.document(capsys, "--yes")
    assert code == 0
    assert document["files"][2]["action"] == "rewrite"
    assert repo.text(CHECK_SKILL) == SKILL_TEXTS[CHECK_SKILL]


def test_an_instruction_file_that_is_not_utf8_fails_and_writes_nothing(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo.fx.root / "CLAUDE.md").write_bytes(b"# Project \xff\n")
    assert repo.setup("--yes") == 1
    err = capsys.readouterr().err
    assert err == (
        f"toki setup: cannot use {repo.fx.root / 'CLAUDE.md'}: not UTF-8 text at byte 11, so"
        " it wrote nothing; save it as UTF-8 text, then run it again\n"
    )
    assert repo.changed() == ["CLAUDE.md"]


def test_no_skill_leaves_both_skills_out(repo: Repo, capsys: pytest.CaptureFixture[str]) -> None:
    code, document = repo.document(capsys, "--yes", "--instructions", "CLAUDE.md", "--no-skill")
    assert code == 0
    assert [f["path"] for f in document["files"]] == [".toki/config.toml", "CLAUDE.md"]
    assert document["left_out"] == [
        {"path": skill, "why": "left out, as --no-skill asked"} for skill in SKILLS
    ]
    assert not (repo.fx.root / ".claude").exists()


def _skill_parts(name: str) -> tuple[str, str]:
    """A shipped skill's front-matter, and its body with every run of space as one."""
    head, body = SKILL_TEXTS[name].removeprefix("---\n").split("\n---\n", 1)
    return head, " ".join(body.split())


def test_the_check_skill_points_at_the_check_and_its_printed_rules() -> None:
    """ADR-0044 d6: it says when it applies, and names each step of the check."""
    head, prose = _skill_parts(CHECK_SKILL)
    assert head.startswith("name: toki-check\ndescription: ")
    assert "before you propose the commit" in head
    for needed in (
        "start `toki check` in the background",
        "follow those rules",
        "`toki instructions --decide`",
        "`toki answer`",
        "a code change included, is your decision; the user need not review them",
        "Report what you changed because of a finding",
        "Never commit, or treat the branch as blocked or cleared",
    ):
        assert needed in prose, needed


def test_the_general_skill_names_each_command_and_leaves_the_check_to_its_own() -> None:
    """ADR-0045 d2, d3: the command for each request, the steps of a sweep, and where the
    decision rules are."""
    head, prose = _skill_parts(TOKI_SKILL)
    assert head.startswith("name: toki\ndescription: ")
    assert "anything but the check of a branch before its commit (toki-check does that)" in head
    for needed in (
        "the `toki-check` skill",
        "`toki status`",
        "`toki setup --yes` once they agree",
        "`toki history`",
        "`toki sweep --out <file outside every repository>`",
        "`toki instructions --decide`",
        "`.toki/sweep.toml`",
    ):
        assert needed in prose, needed


def test_the_general_skill_names_what_a_sweep_reads_and_writes() -> None:
    """Its deliberate-copies example is one toki takes, it names no shipped config (the
    default differs by machine: ADR-0048), and the report's fields it names are the report's."""
    text = SKILL_TEXTS[TOKI_SKILL]
    assert not re.findall(r'extends = "v[\w-]+"', text)
    assert 'extends = "<config>"`, the shipped\n   config `toki status` names' in text
    example = textwrap.dedent(text.split("```toml\n")[1].split("```")[0])
    (entry,) = parse_sweep_file(tomllib.loads(example))
    assert entry.reason
    named = {"roll_up", *roll_up(()), "pairs", *(layer.value for layer in GroupLayer)}
    for name in named:
        assert f"`{name.replace('_copies', ' copies')}`" in text, name
    doc = SweepResult("abc", "v6", "model-x", (), (group(),)).to_dict()
    assert "roll_up" in doc and "pairs" in group().to_dict()


@pytest.mark.parametrize("skill", SKILLS)
def test_a_skill_names_no_harness_and_holds_no_decision_rule(skill: str) -> None:
    """ADR-0044 d6, ADR-0045 d3."""
    text = SKILL_TEXTS[skill]
    for rule in ("Keep both", "default", "git log -L", "(1)", "Famil", "--agent", "evidence ("):
        assert rule not in text, rule
    for barred in ("~/", "/home/", ".venv", "scripts/", "uv run", "CLAUDE.md", "AGENTS.md"):
        assert barred not in text
    for barred in ("yotamake", "harness", "/simplify", "plugin", "claude"):
        assert barred not in text.lower()


def test_this_repository_holds_the_shipped_section_and_skills() -> None:
    """This repository runs what it ships: `toki setup` here would change nothing, so a change
    to `instructions.md` or a skill needs `uv run toki setup` in the same branch."""
    top = Path(__file__).resolve().parents[1]
    claude = (top / "CLAUDE.md").read_text(encoding="utf-8")
    assert files.with_instructions(claude)[0] == claude
    assert {n: (top / n).read_text(encoding="utf-8") for n in SKILLS} == SKILL_TEXTS


@pytest.mark.parametrize("old", ["toki review\r\n", None])
def test_only_the_section_changes_and_every_other_byte_stays(
    repo: Repo, capsys: pytest.CaptureFixture[str], old: str | None
) -> None:
    """A10 (F46): a file with CRLF line ends, its section replaced or added, keeps every byte
    outside the section; the section takes the file's line ends."""
    before = "# Project\r\n\r\nKeep this.  \r\n\r\n\r\n"
    after = "## Testing\r\n\r\nRun the tests.\r\nno end"
    held = f"{SECTION}\r\n\r\n{old}\r\n" if old else ""
    (repo.fx.root / "CLAUDE.md").write_bytes((before + held + after).encode())
    assert repo.setup("--yes", "--no-skill") == 0
    capsys.readouterr()
    section = files.instructions_text().strip("\n").replace("\n", "\r\n") + "\r\n"
    written = (repo.fx.root / "CLAUDE.md").read_bytes().decode()
    if old:
        assert written == before + section + "\r\n" + after
    else:
        assert written == before + after + "\r\n\r\n" + section


def test_main_and_config_not_applied_to_a_kept_config_are_said_so(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """F31: a kept `.toki/config.toml` takes neither, and the summary says so of each; the
    main branch it shows is the one later commands use."""
    repo.fx.write(".toki/config.toml", 'extends = "v6"\n')
    repo.fx._git("branch", "work")
    assert repo.setup("--yes", "--main", "work", "--config", "v1") == 0
    out = capsys.readouterr().out
    assert "  main branch:    main\n" in out
    assert "  --main work: not saved, as .toki/config.toml is kept as it is; " in out
    assert "  --config v1: not used, as .toki/config.toml is kept as it is; " in out
    code, document = repo.document(capsys, "--yes", "--main", "work")
    assert code == 0
    assert [n["option"] for n in document["not_applied"]] == ["--main work"]
    assert repo.text(".toki/config.toml") == 'extends = "v6"\n'


def test_json_on_a_terminal_says_why_it_asked_no_one(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """F50: `--json` asks no one, and its document says so; F49: after a write, the next step."""
    _terminal(monkeypatch)
    code, document = repo.document(capsys)
    assert code == 0 and document["status"] == "not_written"
    assert document["next"].startswith("--json asks no one, so nothing was written: add --yes")
    code, document = repo.document(capsys, "--yes")
    assert document["next"] == (
        f"commit .toki/config.toml, CLAUDE.md, {CHECK_SKILL} and {TOKI_SKILL}, so every clone"
        " of the repository has them; then `toki check` checks the work on your branch"
    )


def test_a_set_up_repository_whose_config_is_bad_is_not_said_to_be_set_up(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write("CLAUDE.md", f"# Project\n\n{files.instructions_text()}")
    repo.fx.write(".toki/config.toml", 'extends = "no-such-config"\n')
    assert repo.setup("--yes", "--no-skill") == 2
    out = capsys.readouterr().out
    assert out.startswith("toki setup: nothing to write, but the checks below found a problem\n")
    assert "this repository is set up" not in out
    assert "  next: fix the problem the checks below name" in out

    # Writing a file does not make a refused config fine: the step is still to fix it.
    repo.fx.write("CLAUDE.md", "# Project\n")
    code, document = repo.document(capsys, "--yes", "--no-skill")
    assert code == 2 and document["next"].startswith("fix the problem the checks below name")
