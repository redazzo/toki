import dataclasses
import re
from collections.abc import Callable, Sequence

from yotadiff.model import (
    FileExports,
    Level,
    LineRange,
    ReExport,
    StatementNode,
    Token,
    TokenKind,
    Unit,
)


class FakeParser:
    """Returns whatever `units_for(path, source)` gives; supports `.ts` and `.tsx` files.

    `units_for` defaults to `toy_ts_units`.
    """

    def __init__(self, units_for: Callable[[str, str], Sequence[Unit]] | None = None) -> None:
        self.units_for = units_for or toy_ts_units

    def supports(self, path: str) -> bool:
        return path.endswith((".ts", ".tsx"))

    def parse(self, path: str, source: str) -> Sequence[Unit]:
        return self.units_for(path, source)

    def exports(self, path: str, source: str) -> FileExports:
        return toy_ts_exports(source)


_EXPORT_FUNCTION = re.compile(r"^export (?:async )?function (\w+)", re.M)
_EXPORT_STAR = re.compile(r"""^export \* from ['"]([^'"]+)['"]""", re.M)
_EXPORT_NAMES = re.compile(r"""^export \{([^}]*)\}(?: from ['"]([^'"]+)['"])?""", re.M)
_IMPORT_NAMES = re.compile(r"""^import \{([^}]*)\} from ['"]([^'"]+)['"]""", re.M)


def toy_ts_exports(source: str) -> FileExports:
    """The exports of code in `toy_ts_units`' style: `export function f`, `export { a, b as c }`
    (with or without `from "<specifier>"`), `export * from "<specifier>"` and
    `import { a, b as c } from "<specifier>"` (an imported name exported again is a re-export),
    one per line."""
    local = [(name, name) for name in _EXPORT_FUNCTION.findall(source)]
    reexports = [ReExport(spec) for spec in _EXPORT_STAR.findall(source)]
    for names, spec in _EXPORT_NAMES.findall(source):
        pairs = []
        for item in filter(None, (n.strip() for n in names.split(","))):
            name, _, alias = item.partition(" as ")
            pairs.append((name.strip(), (alias or name).strip()))
        if spec:
            reexports.append(ReExport(spec, tuple(pairs)))
        else:
            local += [(alias, name) for name, alias in pairs]
    imported = {
        (alias or name).strip(): (spec, name.strip())
        for names, spec in _IMPORT_NAMES.findall(source)
        for name, _, alias in (n.partition(" as ") for n in names.split(",") if n.strip())
    }
    reexports += [
        ReExport(imported[name][0], ((imported[name][1], exported),))
        for exported, name in local
        if name in imported
    ]
    own = tuple((exported, name) for exported, name in local if name not in imported)
    return FileExports(own, tuple(reexports))


_FUNCTION = re.compile(r"^(export )?(?:async )?function (\w+)")
_BLOCK = re.compile(r"^(\s+)(for|while|if)\b.*\{$")
_TOKEN = re.compile(r'(?P<string>"[^"]*"|\'[^\']*\')|(?P<number>\d+(?:\.\d+)?)|(?P<word>[\w$]+)|\S')
_KEYWORDS = frozenset(
    [
        "async",
        "await",
        "break",
        "const",
        "continue",
        "else",
        "export",
        "for",
        "function",
        "if",
        "in",
        "let",
        "new",
        "of",
        "return",
        "this",
        "throw",
        "while",
    ]
)


def toy_ts_units(path: str, source: str) -> list[Unit]:
    """A line-based stand-in for the TypeScript parser, for code laid out in a fixed style.

    A function starts at a column-0 `function name` (optionally `export`, `async`) and ends at
    the next line that is exactly `}`. Inside it, a block starts at an indented line opening a
    `for`, `while` or `if` with `{` at the end, and ends at the next line with the same indent
    that starts with `}`. Block symbols are `<function>.<keyword>@<n>`, numbered from 1.

    Units carry tokens (from a regex: words, numbers, quoted strings, punctuation) and one
    statement node per line between the first and the last, blank and `}` lines left out.
    """
    lines = source.splitlines()
    functions: list[Unit] = []
    blocks: list[Unit] = []
    i = 0
    while i < len(lines):
        m = _FUNCTION.match(lines[i])
        if not m:
            i += 1
            continue
        end = next((j for j in range(i + 1, len(lines)) if lines[j] == "}"), len(lines) - 1)
        fn = _unit(path, m.group(2), Level.FUNCTION, lines, i, end, None)
        fn = dataclasses.replace(fn, exported=m.group(1) is not None)
        functions.append(fn)
        n = 0
        for b in range(i + 1, end):
            bm = _BLOCK.match(lines[b])
            if not bm:
                continue
            indent = bm.group(1)
            close = next(
                (j for j in range(b + 1, end) if lines[j].startswith(indent + "}")), end - 1
            )
            n += 1
            symbol = f"{fn.symbol}.{bm.group(2)}@{n}"
            blocks.append(_unit(path, symbol, Level.BLOCK, lines, b, close, fn.id))
        i = end + 1
    return functions + blocks


def _unit(
    path: str,
    symbol: str,
    level: Level,
    lines: list[str],
    first: int,
    last: int,
    parent: str | None,
) -> Unit:
    """The unit on 0-based lines `first`..`last`, with toy tokens and statement nodes."""
    code = "\n".join(lines[first : last + 1])
    tokens = tuple(_token(m) for m in _TOKEN.finditer(code))
    statements = []
    offset = len(lines[first]) + 1
    for n in range(first + 1, last):
        text = lines[n]
        if text.strip() and text.strip() != "}":
            indent = len(text) - len(text.lstrip())
            span = LineRange(n + 1, n + 1)
            start, end = offset + indent, offset + len(text)
            nodes = sum(start <= t.start and t.end <= end for t in tokens)  # toy: its tokens
            statements.append(StatementNode("line", span, start, end, nodes))
        offset += len(text) + 1
    return Unit(
        path,
        symbol,
        level,
        LineRange(first + 1, last + 1),
        code,
        tokens=tokens,
        statements=tuple(statements),
        parent=parent,
    )


def _token(m: re.Match[str]) -> Token:
    if m.lastgroup in ("string", "number"):
        return Token(m.group(), TokenKind.LITERAL, m.start(), m.end(), m.lastgroup)
    if m.group() in _KEYWORDS:
        kind = TokenKind.KEYWORD
    else:
        kind = TokenKind.IDENTIFIER if m.lastgroup == "word" else TokenKind.OTHER
    return Token(m.group(), kind, m.start(), m.end())
