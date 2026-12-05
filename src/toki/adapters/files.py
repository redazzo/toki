"""The command line's own files: the versioned TOML config it reads (a file, one the package
ships, or the repository's own `.toki/config.toml`), the instruction text the package ships,
and the JSON it writes.

Kept in `adapters/` because file I/O stays out of the rest of the package (CLAUDE.md,
Boundaries). No port: only `cli.py`, `commands.py` and `adapters/home.py` (and `experiments/`,
ADR-0002) use it, never a stage.
"""

import json
import os
import tempfile
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from toki.model import Config, ConfigError, config_from_mapping, resolve_config

# The versioned configs the package ships (`src/toki/configs/v<N>.toml`), in the wheel too.
_SHIPPED = resources.files("toki") / "configs"
_SUFFIX = ".toml"
# The instruction a repository puts in its `CLAUDE.md` or `AGENTS.md`, in the wheel too.
_INSTRUCTIONS = resources.files("toki") / "instructions.md"
# A repository's own config, at its root, used when no `--config` is given (ADR-0021, d8).
REPOSITORY_CONFIG = Path(".toki") / "config.toml"


type ConfigKind = Literal["repository", "shipped", "path"]


@dataclass(frozen=True, slots=True)
class LoadedConfig:
    """A config, where it came from (a shipped config's name or a file's path), and the keys
    the file set on top of the shipped config it `extends`, under that config's version:
    none for a shipped config or a file with a version of its own (ADR-0021, decision 8).
    `kind` says which source it is: the repository's own `REPOSITORY_CONFIG`, a shipped
    config, or a file `--config` named by its path."""

    config: Config
    source: str
    overrides: Mapping[str, object] = field(default_factory=dict)
    kind: ConfigKind = "path"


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
    (`resolve_config` has the rules; ADR-0021, decision 8).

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


def load_shipped_config(name: str) -> Config:
    """The shipped config of that name. Raises `ConfigError`, naming the ones shipped, when
    there is none."""
    return config_from_mapping(_toml(_shipped_text(name), f"config {name}"))


def read_config(name_or_path: str) -> LoadedConfig:
    """The config a `--config` value names: a shipped config for a bare name (`v2`: no
    directory part and no `.toml` ending), else the TOML file at that path."""
    if is_config_name(name_or_path):
        return LoadedConfig(load_shipped_config(name_or_path), name_or_path, kind="shipped")
    return read_config_file(Path(name_or_path))


def is_config_name(name_or_path: str) -> bool:
    """Whether a `--config` value is a shipped config's bare name, not a file's path."""
    path = Path(name_or_path)
    return path.name == name_or_path and path.suffix != _SUFFIX


def _from_data(data: dict[str, Any], source: str) -> LoadedConfig:
    names = shipped_config_versions()
    name = data.get("extends")
    if isinstance(name, str) and name not in names:
        try:
            load_shipped_config(name)  # raises, naming the shipped configs
        except ConfigError as e:
            raise ConfigError(f"extends: {e}") from e
    config, overrides = resolve_config(data, {n: load_shipped_config(n) for n in names})
    return LoadedConfig(config, source, overrides)


def _file_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {e.strerror or e}") from e
    except UnicodeDecodeError as e:
        raise ConfigError(f"cannot read {path}: not UTF-8 text") from e


def _shipped_text(name: str) -> str:
    shipped = shipped_config_versions()
    if name not in shipped:
        raise ConfigError(
            f"no shipped config named {name!r}; shipped: {', '.join(shipped)} "
            f"(for a file of your own, give its path, such as ./my{_SUFFIX})"
        )
    return (_SHIPPED / f"{name}{_SUFFIX}").read_text(encoding="utf-8")


def _toml(text: str, source: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{source} is not valid TOML: {e}") from e


def instructions_text() -> str:
    """The instruction text the package ships, as `toki instructions` prints it."""
    return _INSTRUCTIONS.read_text(encoding="utf-8")


def dumps_json(document: object) -> str:
    """`document` as the indented JSON the CLI writes, ending in a newline."""
    return json.dumps(document, indent=2) + "\n"


def write_json(path: Path, document: object) -> None:
    """`document` as `dumps_json` gives it, in `path`, its parent directories created. The file
    is written whole: a temporary file beside it, then a rename, so a stopped run never leaves
    a half-written one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(dumps_json(document))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
