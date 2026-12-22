"""A repository to run toki's commands in, on the test path as `fixtures`."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from fixtures.git_repo import GitFixture
from toki import cli


class CliRepo:
    """A repository in `tmp` with `files` in its first commit (`base`), a home beside it, and,
    given `config`, a config file of that text which every command is run with."""

    def __init__(self, tmp: Path, files: Mapping[str, str], config: str | None = None) -> None:
        self.fx = GitFixture(tmp / "repo")
        for path, text in files.items():
            self.fx.write(path, text)
        self.base = self.fx.commit("base")
        self.home = tmp / "home"
        self.config = tmp / "t1.toml"
        self._config_args: list[str] = []
        if config is not None:
            self.config.write_text(config)
            self._config_args = ["--config", str(self.config)]

    def args(self, *extra: str, repo: Path | None = None) -> list[str]:
        """The options that run a command here, or in `repo`, then `extra`."""
        where = ["-C", str(repo or self.fx.root), "--home", str(self.home)]
        return [*where, *self._config_args, *extra]

    def toki(self, command: str, *extra: str, repo: Path | None = None) -> int:
        """The exit code of `command` run here, or in `repo`."""
        return cli.main([command, *self.args(*extra, repo=repo)])

    def document_of(
        self, capsys: pytest.CaptureFixture[str], command: str, *extra: str
    ) -> tuple[int, Any]:
        """The exit code and JSON document of `command` run with `--json`."""
        code = self.toki(command, "--json", *extra)
        return code, json.loads(capsys.readouterr().out)
