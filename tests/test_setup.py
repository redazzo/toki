"""`toki setup` (A13): real git in a temporary repository; the judge's and embedder's
readiness faked, as in `test_status`, so its closing checks load no model and call nothing."""

import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fixtures import GitFixture

from toki import cli, pipeline
from toki.adapters import files

SECTION = files.INSTRUCTIONS_HEADING


class Repo:
    def __init__(self, tmp: Path) -> None:
        self.fx = GitFixture(tmp / "repo")
        self.fx.write("src/cart/total.ts", "export const total = 1;\n")
        self.fx.write("packages/api/index.ts", "export const api = 1;\n")
        self.fx.write("node_modules/x/lib/y.ts", "export const y = 1;\n")  # excluded
        self.fx.write("tests/fixtures/lib/z.ts", "export const z = 1;\n")  # not at the top
        self.head = self.fx.commit("base")
        self.home = tmp / "home"

    def setup(self, *extra: str) -> int:
        return cli.main(["setup", "-C", str(self.fx.root), "--home", str(self.home), *extra])

    def document(self, capsys: pytest.CaptureFixture[str], *extra: str) -> tuple[int, Any]:
        code = self.setup("--json", *extra)
        return code, json.loads(capsys.readouterr().out)

    def text(self, name: str) -> str:
        return (self.fx.root / name).read_text()

    def changed(self) -> list[str]:
        """The files changed or added since the last commit, so nothing else was written."""
        listed = self.fx._git("ls-files", "--modified", "--others", "--exclude-standard")
        return sorted(listed.splitlines())


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None) -> Repo:
    monkeypatch.setattr(pipeline, "judge_problem", lambda config: None)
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


def test_with_no_terminal_and_no_yes_it_prints_what_it_would_write_and_writes_nothing(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    assert repo.setup() == 0
    out = capsys.readouterr().out
    assert out.startswith("toki setup: wrote nothing, as no one could be asked")
    assert "toki setup --yes" in out.splitlines()[0]
    assert 'extends = "v2"' in out and SECTION in out and "\ntoki status:" in out
    assert "to Anthropic" in " ".join(out.split())
    assert repo.changed() == []

    code, document = repo.document(capsys)
    assert code == 0 and document["status"] == "not_written"
    assert document["main_branch"] == "main"
    assert document["source_roots"] == ["src", "packages"]
    assert document["judge_sends_code_to"] == "Anthropic"
    assert [(f["path"], f["action"], f["written"]) for f in document["files"]] == [
        (".toki/config.toml", "create", False),
        ("CLAUDE.md", "create", False),
    ]
    assert document["checks"]["status"] == "ok"
    assert repo.changed() == []


def test_yes_writes_the_config_and_instructions_and_a_second_run_writes_nothing(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write("AGENTS.md", "# Agents\n\nBe kind.\n")
    repo.fx.commit("agents")
    code, document = repo.document(capsys, "--yes")
    assert code == 0 and document["status"] == "ok"
    assert [f["path"] for f in document["files"] if f["written"]] == [
        ".toki/config.toml",
        "AGENTS.md",
    ]
    config = repo.text(".toki/config.toml")
    assert 'extends = "v2"\nsource_roots = ["src", "packages"]\n' in config
    agents = repo.text("AGENTS.md")
    assert agents.startswith("# Agents\n\nBe kind.\n\n" + SECTION)
    assert agents.endswith(files.instructions_text().strip("\n") + "\n")
    # The closing checks read the file it wrote.
    assert document["checks"]["items"]["config"]["found"].startswith("v2, from the repository's")
    assert repo.changed() == [".toki/config.toml", "AGENTS.md"]
    assert repo.fx._git("rev-parse", "HEAD") != repo.head  # the agents commit, none of setup's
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
    err = _terminal(monkeypatch, "y", "n")
    assert repo.setup() == 0
    asked = err.getvalue()
    assert "Write .toki/config.toml? [y/N]" in asked and 'extends = "v2"' in asked
    assert "Write CLAUDE.md? [y/N]" in asked and SECTION in asked
    out = capsys.readouterr().out
    assert out.startswith("toki setup: wrote .toki/config.toml\n")
    assert "CLAUDE.md: left as it was, as you said no" in out
    assert (repo.fx.root / ".toki/config.toml").exists()
    assert repo.text("CLAUDE.md") == "# Project\n"


def test_with_both_or_neither_file_it_asks_which_and_that_answer_is_the_yes(
    repo: Repo, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    err = _terminal(monkeypatch, "2", "n")  # which file is asked first
    assert repo.setup() == 0
    asked = err.getvalue()
    assert "CLAUDE.md or AGENTS.md?" in asked
    assert asked.index(SECTION) < asked.index("CLAUDE.md or AGENTS.md?")  # shown first
    assert "Write AGENTS.md?" not in asked
    assert not (repo.fx.root / ".toki/config.toml").exists()
    assert repo.text("AGENTS.md").startswith(SECTION)
    assert not (repo.fx.root / "CLAUDE.md").exists()
    capsys.readouterr()


@pytest.mark.parametrize("answers", [(), ("", "")])
def test_a_blank_answer_or_the_end_of_input_writes_nothing(
    repo: Repo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    answers: tuple[str, ...],
) -> None:
    err = _terminal(monkeypatch, *answers)
    assert repo.setup() == 0
    assert "CLAUDE.md or AGENTS.md?" in err.getvalue()
    assert repo.changed() == []
    assert capsys.readouterr().out.startswith("toki setup: wrote nothing, as you said no")


def test_a_refused_home_writes_nothing(repo: Repo, capsys: pytest.CaptureFixture[str]) -> None:
    inside = repo.fx.root / ".home"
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
    cli.main(["status", "--json", "-C", str(repo.fx.root), "--home", str(repo.home)])
    found = json.loads(capsys.readouterr().out)["items"]["config"]["found"]
    assert found.endswith("has no .toki/config.toml of its own, which toki setup writes")


def test_with_instructions_adds_one_section_to_any_text() -> None:
    section = files.instructions_text().strip("\n")
    assert files.with_instructions(None) == (section + "\n", False)
    assert files.with_instructions("") == (section + "\n", False)
    assert files.with_instructions("# A\n\n\n") == (f"# A\n\n{section}\n", False)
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
    assert cli.main(["status", "-C", str(repo.fx.root), "--home", str(repo.home), "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["items"]["main_branch"]["found"].startswith("work; ")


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
