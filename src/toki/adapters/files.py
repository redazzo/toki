"""The command line's own files: the versioned TOML config it reads (a file, or one the package
ships), the instruction text the package ships, and the JSON it writes.

Kept in `adapters/` because file I/O stays out of the rest of the package (CLAUDE.md,
Boundaries). No port: only `cli.py`, `review.py` and `adapters/review_home.py` (and `experiments/`,
ADR-0002) use it, never a stage.
"""

import json
import os
import tempfile
import tomllib
from importlib import resources
from pathlib import Path

from toki.model import Config, ConfigError, config_from_mapping

# The versioned configs the package ships (`src/toki/configs/v<N>.toml`), in the wheel too.
_SHIPPED = resources.files("toki") / "configs"
_SUFFIX = ".toml"
# The instruction a repository puts in its `CLAUDE.md` or `AGENTS.md`, in the wheel too.
_INSTRUCTIONS = resources.files("toki") / "instructions.md"


def load_config(path: Path) -> Config:
    """The `Config` in a TOML file (keys are `Config` field names; `version` required).

    Raises `ConfigError` when the file cannot be read, is not TOML, or holds a bad value.
    """
    return _parse(_file_text(path), str(path))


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
    return _parse(_shipped_text(name), f"config {name}")


def load_config_named(name_or_path: str) -> Config:
    """The `Config` a `--config` value names: a shipped config for a bare name (`v2`: no
    directory part and no `.toml` ending), else the TOML file at that path."""
    if is_config_name(name_or_path):
        return load_shipped_config(name_or_path)
    return load_config(Path(name_or_path))


def config_version_named(name_or_path: str) -> str:
    """The `version` of the config a `--config` value names, as `load_config_named` reads the
    value, without checking the rest of it. Raises `ConfigError`, saying why, when it cannot be
    read or holds no version."""
    try:
        version = tomllib.loads(_config_text(name_or_path)).get("version")
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{name_or_path} is not valid TOML: {e}") from e
    if not isinstance(version, str):
        raise ConfigError(f"no version in {name_or_path}")
    return version


def is_config_name(name_or_path: str) -> bool:
    """Whether a `--config` value is a shipped config's bare name, not a file's path."""
    path = Path(name_or_path)
    return path.name == name_or_path and path.suffix != _SUFFIX


def _config_text(name_or_path: str) -> str:
    """The text of the config a `--config` value names: shipped for a bare name, else a file."""
    if is_config_name(name_or_path):
        return _shipped_text(name_or_path)
    return _file_text(Path(name_or_path))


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


def _parse(text: str, source: str) -> Config:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{source} is not valid TOML: {e}") from e
    return config_from_mapping(data)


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
