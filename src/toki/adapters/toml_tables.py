"""Checks shared by the readers of the target repository's TOML declarations
(`module_map.py`'s override file, `sweep_file.py`'s sweep file): each raises its reader's
own error class."""

from collections.abc import Callable, Sequence
from typing import Any, NoReturn

from toki.model import is_repo_glob

# How both readers say a list that is not all text.
TEXT_LIST = "must be a list of text"


class TableChecks:
    """The checks for one reader, raising `error(message)` on a failure."""

    def __init__(self, error: Callable[[str], Exception]) -> None:
        self._error = error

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
