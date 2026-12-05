"""Checks shared by the readers of the target repository's TOML declarations
(`module_map.py`'s override file, `sweep_file.py`'s sweep file): each raises its reader's
own error class."""

from collections.abc import Callable
from typing import Any, NoReturn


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
