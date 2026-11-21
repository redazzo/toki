"""The `Parser` port: units, sub-blocks, tokens and statement nodes of one source file."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from yotadiff.model import Unit


@runtime_checkable
class Parser(Protocol):
    """A source parser. Syntax errors are tolerated, not raised; any other failure raises
    `AdapterError`."""

    def supports(self, path: str) -> bool:
        """True when this parser handles the file's language."""
        ...

    def parse(self, path: str, source: str) -> Sequence[Unit]:
        """Every function unit in the file, then its sub-blocks (`Level.BLOCK`, `parent` set).

        Units carry tokens, statement nodes and export status; nothing is filtered here.
        """
        ...
