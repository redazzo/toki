"""Path globs and roots: the F4 exclusion filter, module paths (ADR-0012) and the sweep's
scope roots (ADR-0015), as pure string matching."""

import functools
import re


def path_excluded(path: str, globs: tuple[str, ...]) -> bool:
    """True when `path` (repo-relative, `/`-separated) matches any of `globs` in full."""
    return any(glob_matches(path, g) for g in globs)


def under_root(path: str, roots: tuple[str, ...]) -> str | None:
    """The part of `path` below the leftmost directory matching one of `roots` at any depth,
    the shortest root on a tie; None when no root matches.

    `src` matches `src/x.ts` and `a/b/src/x.ts`; a root of several segments (`packages/api`)
    matches them together at any depth. A root never matches the file name itself. The check's
    `module_of` matches a root at the top only; this is the sweep's scope (ADR-0015).
    """
    p = "/" + path
    hits: list[tuple[int, int]] = []
    for root in roots:
        r = f"/{root.strip('/')}/"
        if (i := p.find(r)) >= 0:
            hits.append((i, i + len(r)))
    return p[min(hits)[1] :] if hits else None


def is_repo_glob(glob: str) -> bool:
    """True when `glob` can name files in a repository: not empty, not absolute, no `..`."""
    return bool(glob) and not glob.startswith("/") and ".." not in glob.split("/")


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
