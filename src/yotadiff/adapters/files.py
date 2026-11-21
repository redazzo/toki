"""The command line's own files: the versioned TOML config it reads and the JSON it writes.

Kept in `adapters/` because file I/O stays out of the rest of the package (CLAUDE.md,
Boundaries). No port: only `cli.py` uses it, never a stage.
"""

import json
import tomllib
from pathlib import Path

from yotadiff.model import Config, ConfigError, config_from_mapping


def load_config(path: Path) -> Config:
    """The `Config` in a TOML file (keys are `Config` field names; `version` required).

    Raises `ConfigError` when the file cannot be read, is not TOML, or holds a bad value.
    """
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {e.strerror or e}") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} is not valid TOML: {e}") from e
    return config_from_mapping(data)


def dumps_json(document: object) -> str:
    """`document` as the indented JSON the CLI writes, ending in a newline."""
    return json.dumps(document, indent=2) + "\n"


def write_json(path: Path, document: object) -> None:
    """`document` as `dumps_json` gives it, in `path`, its parent directories created."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps_json(document), encoding="utf-8")
