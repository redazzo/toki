"""Path globs: the F4 exclusion filter on file paths, as pure string matching."""

import functools
import re


def path_excluded(path: str, globs: tuple[str, ...]) -> bool:
    """True when `path` (repo-relative, `/`-separated) matches any of `globs` in full."""
    return any(_glob(g).fullmatch(path) for g in globs)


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
