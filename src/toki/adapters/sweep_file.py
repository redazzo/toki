"""The sweep's deliberate copies, read from the target repository (ADR-0037, decision 5).

`.toki/sweep.toml` at the commit being swept, read through the `Repo` port as the module
map's override is (ADR-0038). Each `[[deliberate]]` entry names code kept in two or more
places on purpose, each place a path glob, and why. The check never reads this file.
No port: `pipeline.py` calls it directly and hands the `deliberate` stage the entries.
"""

import tomllib
from typing import Any

from toki.adapters.toml_tables import TableChecks
from toki.model import AdapterError, DeliberateCopy, is_repo_glob
from toki.ports import Repo

_NAME = "sweep_file"
SWEEP_FILE_PATH = ".toki/sweep.toml"
_TOP_KEYS = frozenset({"deliberate"})
_ENTRY_KEYS = frozenset({"paths", "reason"})
# What the file should hold, the end of every message about one that is invalid.
_SHOULD_HOLD = (
    "each [[deliberate]] entry holds paths, two or more globs from the top of the repository,"
    " and reason, why the code is kept in each place; fix the file, commit it and sweep again"
)


class SweepFileError(AdapterError):
    """The sweep file cannot be read or is invalid: the sweep stops (ADR-0037, decision 6).
    An invalid file's message ends with what the file should hold."""

    def __init__(self, message: str, invalid: bool = True) -> None:
        end = f"; {_SHOULD_HOLD}" if invalid else ""
        super().__init__(_NAME, f"{SWEEP_FILE_PATH}: {message}{end}")


_checks = TableChecks(SweepFileError)
_fail = _checks.fail
_no_unknown_keys = _checks.no_unknown_keys


def read_deliberate_copies(repo: Repo, rev: str) -> tuple[DeliberateCopy, ...]:
    """The deliberate copies `.toki/sweep.toml` declares at `rev`, in file order; none
    when the file is absent.

    Raises `SweepFileError` when the file is not readable TOML or any entry is invalid: a
    half-read file would report copies someone declared deliberate.
    """
    if SWEEP_FILE_PATH not in repo.files_at(rev):
        return ()
    try:
        text = repo.read_file(rev, SWEEP_FILE_PATH)
    except AdapterError as e:  # its reason, without the name of the part that raised it
        raise SweepFileError(f"cannot be read: {e.reason}", invalid=False) from e
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise SweepFileError(f"not valid TOML ({e})") from e
    return parse_sweep_file(data)


def parse_sweep_file(data: dict[str, Any]) -> tuple[DeliberateCopy, ...]:
    """The entries a sweep file's TOML declares. Raises `SweepFileError` on an unknown key,
    an entry with fewer than two distinct paths, a glob that is empty, absolute or holds
    `..`, or no `reason`."""
    _no_unknown_keys(data, _TOP_KEYS, "the file")
    tables = data.get("deliberate", [])
    if not isinstance(tables, list):
        _fail("deliberate must be an array of tables ([[deliberate]])")
    return tuple(_entry(n, t) for n, t in enumerate(tables, start=1))


def _entry(n: int, table: object) -> DeliberateCopy:
    where = f"deliberate entry {n}"
    if not isinstance(table, dict):
        _fail(f"{where} must be a table")
    _no_unknown_keys(table, _ENTRY_KEYS, where)
    paths = table.get("paths")
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        _fail(f"{where}: paths must be a list of strings")
    if len(set(paths)) < 2:
        _fail(f"{where}: paths needs two or more different globs")
    for glob in paths:
        if not is_repo_glob(glob):
            _fail(f"{where}: bad path glob {glob!r} (repo-relative, no '..')")
    reason = table.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        _fail(f"{where} needs a reason")
    return DeliberateCopy(tuple(paths), reason)
