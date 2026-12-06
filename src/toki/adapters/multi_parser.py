"""One `Parser` over several languages: each file goes to the parser of its suffix.

Stages see one parser and route nothing themselves. Each language's parser is built the first
time a file of its language is parsed, so `supports` alone, as `toki status` uses it, never
loads tree-sitter.
"""

from collections.abc import Callable, Sequence
from functools import cache

from toki.model import FileExports, Unit
from toki.ports import Parser

# A language: the file suffixes it reads, and how to build its parser.
Language = tuple[tuple[str, ...], Callable[[], Parser]]


def _typescript() -> Parser:
    from toki.adapters.ts_parser import TypeScriptParser

    return TypeScriptParser()


def _python() -> Parser:
    from toki.adapters.py_parser import PythonParser

    return PythonParser()


# What `TypeScriptParser.supports` and `PythonParser.supports` accept, said here so that
# testing a suffix imports neither parser.
LANGUAGES: tuple[Language, ...] = (
    ((".ts", ".mts", ".cts", ".tsx"), _typescript),
    ((".py", ".pyi"), _python),
)


class MultiParser:
    """Dispatches `parse` and `exports` to the first language whose suffixes the path ends
    with, building that language's parser once, on first use."""

    def __init__(self, languages: Sequence[Language] = LANGUAGES) -> None:
        # Each builder cached, so a language's parser is built once.
        self._languages = tuple((suffixes, cache(build)) for suffixes, build in languages)

    def supports(self, path: str) -> bool:
        return self._index(path) is not None

    def parse(self, path: str, source: str) -> Sequence[Unit]:
        return self._parser(path).parse(path, source)

    def exports(self, path: str, source: str) -> FileExports:
        return self._parser(path).exports(path, source)

    def _index(self, path: str) -> int | None:
        return next(
            (i for i, (suffixes, _) in enumerate(self._languages) if path.endswith(suffixes)),
            None,
        )

    def _parser(self, path: str) -> Parser:
        i = self._index(path)
        if i is None:
            raise ValueError(f"no parser reads {path}; ask supports() first")
        return self._languages[i][1]()
