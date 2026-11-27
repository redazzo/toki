"""Path globs: the F4 exclusion filter and module paths (ADR-0012), as pure string matching."""

import functools
import re


def path_excluded(path: str, globs: tuple[str, ...]) -> bool:
    """True when `path` (repo-relative, `/`-separated) matches any of `globs` in full."""
    return any(glob_matches(path, g) for g in globs)


def has_wildcard(text: str) -> bool:
    """True when `text` (a glob or one segment of one) holds `*` or `?`."""
    return "*" in text or "?" in text


def glob_matches(path: str, glob: str) -> bool:
    """True when `path` (repo-relative, `/`-separated) matches `glob` in full."""
    return _glob(glob).fullmatch(path) is not None


@functools.cache
def _glob(pattern: str) -> re.Pattern[str]:
    """A path glob as a regex: `*` and `?` stay within one directory, `**/` spans any number."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:[^/]*/)*")
            i += 3
        elif pattern.startswith("/**", i) and i + 3 == len(pattern):
            out.append("(?:/.*)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        else:
            c = pattern[i]
            out.append("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c))
            i += 1
    return re.compile("".join(out))
