"""The command line's own files: the versioned TOML config it reads (a file, one the package
ships, or the repository's own `.toki/config.toml`), the four texts the package ships for a
coding session (the section, the decision rules and two skills; ADR-0045, decision 1), the
JSON it writes, and the files `toki setup` writes in a repository: its `.toki/config.toml`,
the toki section of its `CLAUDE.md` or `AGENTS.md`, and the skills (ADR-0045, decision 4).

Kept in `adapters/` because file I/O stays out of the rest of the package (CLAUDE.md,
Boundaries). No port: only `cli.py`, `commands.py` and `adapters/home.py` (and `experiments/`,
ADR-0033) use it, never a stage.
"""

import errno
import json
import os
import re
import tempfile
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from importlib import metadata, resources
from pathlib import Path
from typing import Any, Literal

from toki.adapters.toml_tables import TableChecks
from toki.model import (
    JUDGE_KEYS,
    Config,
    ConfigError,
    config_from_mapping,
    os_words,
    resolve_config,
)

_checks = TableChecks(ConfigError)

# The versioned configs the package ships (`src/toki/configs/v<N>.toml`), in the wheel too.
_SHIPPED = resources.files("toki") / "configs"
_SUFFIX = ".toml"
# The section a repository puts in its `CLAUDE.md` or `AGENTS.md`, in the wheel too.
_INSTRUCTIONS = resources.files("toki") / "instructions.md"
# The decision rules `toki check` prints after its findings (ADR-0042, decision 3).
_DECISION_RULES = resources.files("toki") / "deciding.md"
# The skills `toki setup` may write, by where each goes in a repository (ADR-0045, decisions
# 1 and 4): each is toki's whole file, holding no decision rule.
CHECK_SKILL_FILE = Path(".claude") / "skills" / "toki-check" / "SKILL.md"
TOKI_SKILL_FILE = Path(".claude") / "skills" / "toki" / "SKILL.md"
_SKILLS = {
    CHECK_SKILL_FILE: resources.files("toki") / "skill.md",
    TOKI_SKILL_FILE: resources.files("toki") / "toki_skill.md",
}
SKILL_FILES = tuple(_SKILLS)
# A repository's own config, at its root, used when no `--config` is given (ADR-0039, d6).
REPOSITORY_CONFIG = Path(".toki") / "config.toml"
# The table of a repository's config that says what toki needs to know of the repository
# (its main branch), outside `Config`: no stored build depends on it.
REPOSITORY_TABLE = "repository"
# The files at a repository's root that can hold the instruction text, the first the default.
INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")
# The heading every version of the instruction text starts with: the toki section it opens
# runs to the next heading of its level or above, outside a fenced code block.
INSTRUCTIONS_HEADING = "## Duplicate check (toki)"
_SECTION_END = re.compile(r"#{1,2}\s")
_FENCE = re.compile(r"\s*(```|~~~)")


type ConfigKind = Literal["repository", "shipped", "path"]


@dataclass(frozen=True, slots=True)
class LoadedConfig:
    """A config, where it came from (a shipped config's name or a file's path), and the keys
    the file set on top of the shipped config it `extends`, under that config's version:
    none for a shipped config or a file with a version of its own (ADR-0039, decision 6).
    `kind` says which source it is: the repository's own `REPOSITORY_CONFIG`, a shipped
    config, or a file `--config` named by its path. `ignored` names the judge keys the config
    set and toki ignored (`JUDGE_KEYS`; ADR-0035, decision 11), sorted: a shipped config's own,
    or a file's, not those of the shipped config it extends."""

    config: Config
    source: str
    overrides: Mapping[str, object] = field(default_factory=dict)
    kind: ConfigKind = "path"
    ignored: tuple[str, ...] = ()


def load_config(path: Path) -> Config:
    """The `Config` in a TOML file (keys are `Config` field names; `version` required), for
    `experiments/`: no `extends`, and any version, a shipped config's too.

    Raises `ConfigError` when the file cannot be read, is not TOML, or holds a bad value.
    """
    return config_from_mapping(_toml(_file_text(path), str(path)))


def read_config_file(path: Path) -> LoadedConfig:
    """The config in a TOML file: keys are `Config` field names, with `version` required,
    unless `extends` names a shipped config the file's keys are set on. A file without
    `extends` whose version is a shipped config's must hold exactly that config's values
    (`resolve_config` has the rules; ADR-0039, decision 6).

    Raises `ConfigError`, naming the file, when it cannot be read, is not TOML, or holds a bad
    key or value.
    """
    data = _toml(_file_text(path), str(path))
    try:
        return _from_data(data, str(path))
    except ConfigError as e:
        raise ConfigError(f"{path}: {e}") from e


def repository_config(root: Path) -> LoadedConfig | None:
    """The repository's own config, `.toki/config.toml` at its top `root`, or None when it has
    none. Raises `ConfigError` as `read_config_file` does."""
    path = root / REPOSITORY_CONFIG
    return replace(read_config_file(path), kind="repository") if path.exists() else None


def repository_main(root: Path) -> str | None:
    """The main branch the repository's own config names (`main` in its `[repository]`
    table, which `toki setup --main` writes), whatever config a command uses; None when it
    has no config, names none, or cannot be read (the config's own check says why)."""
    path = root / REPOSITORY_CONFIG
    if not path.exists():
        return None
    try:
        return _repository_table(_toml(_file_text(path), str(path))).get("main")
    except ConfigError:
        return None


def _repository_table(data: Mapping[str, Any]) -> dict[str, str]:
    """A config's `[repository]` table: what it says of the repository, not of the check, so
    no part of `Config`. Raises `ConfigError` when it is not a table of known keys whose values
    are non-empty strings."""
    table = data.get(REPOSITORY_TABLE, {})
    if not isinstance(table, dict):
        _checks.fail(
            f"{REPOSITORY_TABLE} must be a table: a line [{REPOSITORY_TABLE}], with main ="
            ' "<branch>" on the line after it'
        )
    _checks.no_unknown_keys(table, frozenset({"main"}), f"[{REPOSITORY_TABLE}]")
    for key, value in table.items():
        if not isinstance(value, str) or not value:
            _checks.fail(f'{key} under [{REPOSITORY_TABLE}] must name a branch, such as "main"')
    return table


def repository_config_unused(root: Path, loaded: LoadedConfig) -> bool:
    """Whether the repository at its top `root` has its own `REPOSITORY_CONFIG` but `loaded`
    is another config, as when `--config` names one."""
    path = root / REPOSITORY_CONFIG
    if loaded.kind == "repository" or not path.exists():
        return False
    return loaded.kind == "shipped" or Path(loaded.source).resolve() != path.resolve()


def shipped_config_versions() -> list[str]:
    """The names of the configs the package ships (`v0`, `v1`, …), oldest first."""
    names = [
        entry.name.removesuffix(_SUFFIX)
        for entry in _SHIPPED.iterdir()
        if entry.name.endswith(_SUFFIX)
    ]
    return sorted(names, key=lambda name: (len(name), name))


# The shipped config that stands in for the default where toki is installed with torch's
# CPU-only build (ADR-0048): `cli.default_config` chooses it, and the `.toki/config.toml`
# `toki setup` writes on top of it says what it is.
# The shipped config a command runs under without `--config`: the current one, not `Config`'s
# own defaults (v0, the prototype).
DEFAULT_CONFIG = "v6"
# The one an install with torch's CPU-only build runs under instead (ADR-0048): `v6` with a
# smaller embedding model and its own cut.
CPU_CONFIG = "v6-cpu"


def torch_is_cpu_only() -> bool:
    """Whether the torch installed beside toki is PyTorch's CPU-only build for Linux, which
    `install.sh` takes on a machine with no NVIDIA card (ADR-0047, decision 2): its version
    ends in `+cpu`. False with no torch, with any other build, and with a torch whose
    metadata cannot be read (an install cut off part way), which must not stop a command.
    Reads the installed package's metadata and imports no torch."""
    try:
        found = metadata.version("torch")
    except Exception:  # no torch, or damaged metadata, whatever it raises
        return False
    return isinstance(found, str) and found.endswith("+cpu")


def load_shipped_config(name: str) -> Config:
    """The shipped config of that name. Raises `ConfigError`, naming the ones shipped, when
    there is none."""
    return config_from_mapping(_toml(_shipped_text(name), f"config {name}"))


def read_config(name_or_path: str) -> LoadedConfig:
    """The config a `--config` value names: a shipped config for a bare name (`v2`: no
    directory part and no `.toml` ending), else the TOML file at that path."""
    if is_config_name(name_or_path):
        try:
            text = _shipped_text(name_or_path)
        except ConfigError as e:  # a name here may have been meant as a file's path
            raise ConfigError(
                f"{e.reason} (for a file of your own, give its path, such as ./my{_SUFFIX})"
            ) from e
        data = _toml(text, f"config {name_or_path}")
        return LoadedConfig(
            config_from_mapping(data), name_or_path, kind="shipped", ignored=_judge_keys(data)
        )
    return read_config_file(Path(name_or_path))


def is_config_name(name_or_path: str) -> bool:
    """Whether a `--config` value is a shipped config's bare name, not a file's path."""
    path = Path(name_or_path)
    return path.name == name_or_path and path.suffix != _SUFFIX


def _from_data(data: dict[str, Any], source: str) -> LoadedConfig:
    _repository_table(data)
    data = {k: v for k, v in data.items() if k != REPOSITORY_TABLE}
    names = shipped_config_versions()
    name = data.get("extends")
    if isinstance(name, str) and name not in names:
        try:
            load_shipped_config(name)  # raises, naming the shipped configs
        except ConfigError as e:
            raise ConfigError(f"extends: {e}") from e
    config, overrides = resolve_config(data, {n: load_shipped_config(n) for n in names})
    return LoadedConfig(config, source, overrides, ignored=_judge_keys(data))


def _judge_keys(data: Mapping[str, object]) -> tuple[str, ...]:
    """The `JUDGE_KEYS` a config's `data` sets, sorted: `resolve_config` and
    `config_from_mapping` drop them, and a command names them in one warning (ADR-0035,
    decision 11)."""
    return tuple(sorted(k for k in data if k in JUDGE_KEYS))


def _not_utf8(e: UnicodeDecodeError) -> str:
    """How a file that is not UTF-8 text is said: the byte, counted from 1, where it stops."""
    return f"not UTF-8 text at byte {e.start + 1}"


def _file_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {os_words(e)}") from e
    except UnicodeDecodeError as e:
        raise ConfigError(f"cannot read {path}: {_not_utf8(e)}") from e


def _shipped_text(name: str) -> str:
    shipped = shipped_config_versions()
    if name not in shipped:
        raise ConfigError(f"no shipped config named {name!r}; shipped: {', '.join(shipped)}")
    return (_SHIPPED / f"{name}{_SUFFIX}").read_text(encoding="utf-8")


def _toml(text: str, source: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{source} is not valid TOML: {e}") from e


def instructions_text() -> str:
    """The section the package ships, as `toki instructions` prints it."""
    return _INSTRUCTIONS.read_text(encoding="utf-8")


def decision_rules_text() -> str:
    """The decision rules the package ships: how to decide and record each finding, as
    `toki check` prints them after its findings and `toki instructions --decide` alone."""
    return _DECISION_RULES.read_text(encoding="utf-8")


def skill_text(name: Path) -> str:
    """The skill the package ships for `name`, one of `SKILL_FILES`, as `toki setup` writes it
    there."""
    return _SKILLS[name].read_text(encoding="utf-8")


def has_instructions(text: str) -> bool:
    """Whether a `CLAUDE.md` or `AGENTS.md` text holds a toki section."""
    return _section(text.splitlines()) is not None


def with_instructions(text: str | None) -> tuple[str, bool]:
    """A `CLAUDE.md` or `AGENTS.md` text (None: no such file yet) with the instruction text
    as its toki section: in place of the one it holds, else added at its end, after a blank
    line. Never two. Every other character stays, line ends included, and the section takes
    the line end of the text's first line. Also whether it replaced a section the text
    held."""
    lines = [] if text is None else text.splitlines(keepends=True)
    end_of = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    section = [line + end_of for line in instructions_text().strip("\n").splitlines()]
    found = _section([line.rstrip("\r\n") for line in lines])
    if found is not None:
        start, end = found
        lines[start:end] = [*section, end_of] if end < len(lines) else section
    else:
        if lines and lines[-1] == lines[-1].rstrip("\r\n"):
            lines[-1] += end_of  # a last line with no line end gets one
        if lines and lines[-1].strip():
            lines.append(end_of)
        lines += section
    return "".join(lines), found is not None


def _section(lines: Sequence[str]) -> tuple[int, int] | None:
    """The start and end line of the toki section in `lines`, or None when there is none."""
    start: int | None = None
    fenced = False
    for i, line in enumerate(lines):
        if _FENCE.match(line):
            fenced = not fenced
        elif fenced:
            continue
        elif start is None and line.rstrip() == INSTRUCTIONS_HEADING:
            start = i
        elif start is not None and _SECTION_END.match(line):
            return start, i
    return None if start is None else (start, len(lines))


def repository_config_text(
    extends: str, source_roots: Sequence[str], main: str | None = None
) -> str:
    """The `.toki/config.toml` `toki setup` writes: `extends` and `source_roots`, and with
    `main` the main branch under `[repository]`, checked by the same rules as any repository
    config, so it never writes one toki would refuse. On top of `CPU_CONFIG` it says, in a
    comment, that everyone who uses the repository then runs the smaller model (ADR-0048,
    decision 3). Where `extends` names a local model,
    it also holds, as comments, the keys that would name a hosted embedding service in its
    place (`_hosted_keys`), for a person to fill in: it sets none and names no service, and
    filled in they are checked by the same rules. Raises `ConfigError` when those rules
    refuse it."""
    source = str(REPOSITORY_CONFIG)
    text = (
        "# toki's settings for this repository, on top of the shipped config it extends;\n"
        "# `toki status` shows what they give.\n"
    )
    if extends == CPU_CONFIG:
        text += (
            f"# {CPU_CONFIG} is the config for a machine with no GPU: a smaller embedding model\n"
            "# that indexes faster there. Everyone who uses this repository runs under it, on\n"
            f"# a GPU too; extends = {json.dumps(DEFAULT_CONFIG)} names the larger model in its"
            " place.\n"
        )
    text += f"extends = {json.dumps(extends)}\nsource_roots = {json.dumps(list(source_roots))}\n"
    keys = _hosted_keys(extends)
    if keys:
        filled = "".join(keys).replace('""', '"https://service.example/v1/embeddings"', 1)
        _from_data(_toml(text + filled.replace('""', '"x"', 2), source), source)
        text += (
            f"\n# To embed through a hosted service in place of the local model {extends} names\n"
            "# (as a toki installed without a local model's packages must), take the `# ` off\n"
            "# the lines below and fill them in. The service then gets this repository's code.\n"
            "# `toki status` says what is still missing.\n"
        ) + "".join(f"# {key}" for key in keys)
    if main is not None:
        text += (
            "\n# What toki needs to know of this repository: its main branch, which every\n"
            "# command uses when --main is not given.\n"
            f"[{REPOSITORY_TABLE}]\nmain = {json.dumps(main)}\n"
        )
    _from_data(_toml(text, source), source)
    return text


def _hosted_keys(extends: str) -> list[str]:
    """The lines a config on top of the shipped config `extends` needs to name a hosted
    embedding service, their values empty: a version of its own, the address, the model and
    the key variable, and an empty instruction where `extends` sets one, which a hosted
    model refuses. None where `extends` names a hosted model already."""
    shipped = load_shipped_config(extends)
    if shipped.hosted_embedder:
        return []
    keys = [
        f"version = {json.dumps(extends + '-hosted')}\n",
        'embedding_url = ""      # the service\'s address, ending in /embeddings\n',
        'embedding_model = ""    # the model, as the service names it\n',
        'embedding_key_env = ""  # the variable that holds your key, never the key itself\n',
    ]
    if shipped.embedding_instruction:
        keys.append(f'embedding_instruction = ""  # {extends}\'s is for its local model\n')
    return keys


def repository_file_exists(root: Path, name: Path | str) -> bool:
    """Whether the repository at its top `root` has the file `name`."""
    return (root / name).is_file()


def same_repository_file(root: Path, first: Path | str, second: Path | str) -> bool:
    """Whether the names `first` and `second` at the repository's top `root` are one file,
    as when one is a symbolic link to the other; False when either is missing."""
    try:
        return (root / first).samefile(root / second)
    except OSError:
        return False


def repository_text(root: Path, name: Path | str) -> str | None:
    """The text of the file `name` at the repository's top `root`, its line ends as they are,
    or None when there is none. Raises `OSError` when it is there but cannot be read or is
    not UTF-8 text."""
    if not repository_file_exists(root, name):
        return None
    path = root / name
    try:
        return path.read_bytes().decode("utf-8")  # line ends as they are
    except UnicodeDecodeError as e:
        raise OSError(errno.EILSEQ, _not_utf8(e), str(path)) from e


def repository_file_is(root: Path, name: Path | str, text: str) -> bool | None:
    """Whether the file `name` at the repository's top `root` holds exactly `text` (as UTF-8
    bytes, so a file that is not UTF-8 text is simply not it), or None when there is none.
    Raises `OSError` when it is there but cannot be read."""
    if not repository_file_exists(root, name):
        return None
    return (root / name).read_bytes() == text.encode("utf-8")


def write_repository_file(root: Path, name: Path | str, text: str) -> Path:
    """Write `text` as the file `name` at the repository's top `root`, whole (as `write_json`
    does), its directories made, keeping the mode of the file it replaces; return its path.
    A symbolic link is written through, so the file it points at gets the text and the link
    stays (`AGENTS.md` linked to `CLAUDE.md`, say). Raises `OSError` when it cannot."""
    path = root / name
    if path.is_symlink():
        path = path.resolve()
    _write_whole(path, text, _own_mode(path))
    return path


def write_report(path: Path, document: object) -> None:
    """`document` as `write_json` writes it, as a file of the person's own (`sweep --out`):
    the mode of the file it replaces, else the one their umask gives a new file, not the
    user-only mode of a file in the home."""
    _write_whole(path, dumps_json(document), _own_mode(path))


def _own_mode(path: Path) -> int:
    """The mode of the file at `path`, else the one the umask gives a new file."""
    if path.exists():
        return path.stat().st_mode & 0o777
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def dumps_json(document: object) -> str:
    """`document` as the indented JSON the CLI writes, ending in a newline."""
    return json.dumps(document, indent=2) + "\n"


def write_json(path: Path, document: object) -> None:
    """`document` as `dumps_json` gives it, in `path`, its parent directories created. The file
    is written whole: a temporary file beside it, then a rename, so a stopped run never leaves
    a half-written one."""
    _write_whole(path, dumps_json(document))


def _write_whole(path: Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    except OSError as e:
        e.filename = str(path)  # the file a person named, not the temporary one beside it
        raise
    try:
        if mode is not None:
            os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
