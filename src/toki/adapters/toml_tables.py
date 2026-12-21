"""Checks shared by the readers of the target repository's TOML declarations
(`module_map.py`'s override file, `sweep_file.py`'s sweep file): each raises its reader's
own error class."""

import tomllib
from collections.abc import Callable, Sequence
from typing import Any, NoReturn

from toki.model import AdapterError, is_repo_glob

# How both readers say a list that is not all text.
TEXT_LIST = "must be a list of text"


class TableChecks:
    """The checks for one reader, raising `error(message)` on a failure, and
    `read_error(message)`, `error` when not given, when its file cannot be read."""

    def __init__(
        self,
        error: Callable[[str], Exception],
        read_error: Callable[[str], Exception] | None = None,
    ) -> None:
        self._error = error
        self._read_error = error if read_error is None else read_error

    def load(self, read: Callable[[], str]) -> dict[str, Any]:
        """The TOML table that `read` returns the text of. Fails when `read` raises an
        `AdapterError` (with its reason) or the text is not valid TOML."""
        try:
            text = read()
        except AdapterError as e:  # its reason, without the name of the part that raised it
            raise self._read_error(f"cannot be read: {e.reason}") from e
        try:
            return tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            raise self._error(f"not valid TOML ({e})") from e

    def fail(self, message: str) -> NoReturn:
        raise self._error(message)

    def no_unknown_keys(self, table: dict[str, Any], known: frozenset[str], where: str) -> None:
        """Fails when `table` has a key outside `known`, naming them, sorted, and `where`."""
        if unknown := sorted(set(table) - known):
            self.fail(f"unknown keys in {where}: {', '.join(unknown)}")

    def repo_globs(self, globs: Sequence[str], where: str) -> None:
        """Fails on the first of `globs` that is not a path from the top of the repository
        (`is_repo_glob`), naming it and `where`."""
        for glob in globs:
            if not is_repo_glob(glob):
                self.fail(
                    f"{where}: bad path glob {glob!r} (a path from the top of the repository,"
                    " no '..')"
                )
