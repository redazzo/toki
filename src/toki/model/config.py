"""The one versioned configuration (N4). Built by `cli.py`, passed to every stage."""

import difflib
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, fields
from enum import Enum, StrEnum
from typing import Any, get_args, get_origin, get_type_hints

from toki.model.errors import ConfigError
from toki.model.paths import path_excluded
from toki.model.records import TransformKind
from toki.model.units import Level, Unit, is_callback


class Representation(StrEnum):
    """The code fed to the embedder and to alignment (F5, decided by E1)."""

    ORIGINAL = "original"
    NORMALISED = "normalised"
    BOTH = "both"

    def texts(self, unit: Unit) -> tuple[str, ...]:
        """The unit's code in this representation: original, normalised, or both in that order.

        A normalised text needs a unit that `prepare` has passed; otherwise `ValueError`.
        """
        if self is Representation.ORIGINAL:
            return (unit.code,)
        if unit.normalised is None:
            raise ValueError(f"unit {unit.id} has no normalised code; run prepare first")
        if self is Representation.NORMALISED:
            return (unit.normalised,)
        return (unit.code, unit.normalised)

    @property
    def parts(self) -> int:
        """How many vectors sit side by side in a unit's row: 2 for `BOTH`, else 1."""
        return 2 if self is Representation.BOTH else 1


# The F4 path filter: tests, type declarations, generated and vendored code.
DEFAULT_EXCLUDE_GLOBS = (
    "**/*.test.*",
    "**/*.spec.*",
    "**/__tests__/**",
    "**/__mocks__/**",
    "**/test/**",
    "**/tests/**",
    "**/fixtures/**",
    "**/*.d.ts",
    "**/*.d.mts",
    "**/*.d.cts",
    "**/node_modules/**",
    "**/vendor/**",
    "**/dist/**",
    "**/*.generated.*",
)


class ModuleMapMode(StrEnum):
    """Where stage 8's module map comes from (ADR-0038): the F14 fallback, or the target
    repository's declarations (`.toki/modules.toml`), falling back when they fail."""

    FALLBACK = "fallback"
    REPOSITORY = "repository"


# The model that names Voyage's API with no `embedding_url` (ADR-0034, decision 3).
VOYAGE_MODEL = "voyage-code-3"

# The judge's keys (ADR-0035, decision 11), and the delivery rule's alignment floor, which
# went with it: no `Config` field reads them. `config_from_mapping` and
# `resolve_config` drop them from any config, shipped or a repository's, so older configs
# still load; `adapters/files.py` names the ones a file set in one warning.
JUDGE_KEYS = frozenset(
    {
        "judge_backend",
        "judge_model",
        "prompt_version",
        "judge_effort",
        "enabled_verdicts",
        "sweep_judge_budget",
        "alignment_threshold",
    }
)

# The keys that must lie in a closed range, with its ends: two cosines and a drift.
_RANGES = (
    ("alignment_tau", -1.0, 1.0),
    ("drift_threshold", 0.0, 2.0),
    ("sweep_near_cut", -1.0, 1.0),
)


@dataclass(frozen=True, slots=True)
class Config:
    """Every setting that changes the check's or the sweep's output. A changed value needs a
    new `version`.

    Defaults are prototype values; phase 0's experiments replace them (E1-E4).
    """

    version: str
    # Stage 2: noise filter (F4) and representation (F5)
    min_statements: int = 5
    min_block_statements: int = 3
    exclude_globs: tuple[str, ...] = DEFAULT_EXCLUDE_GLOBS
    source_roots: tuple[str, ...] = ("src",)
    representation: Representation = Representation.ORIGINAL
    # Stage 2: keep the sub-blocks of anonymous callbacks' bodies (`callback@<n>`), which the
    # parser always emits; off drops them before anything else sees them
    callback_blocks: bool = False
    # Stages 2 and 4: hash proof (ADR-0036). Named nodes a statement run needs to be hashed and
    # paired by hash; 0 turns hash proof off
    hash_min_nodes: int = 0
    # Stage 4: hash pairs one diff function may get, largest run first (ADR-0036, decision 8)
    hash_max_pairs: int = 3
    # Stage 3: embedding
    embedding_model: str = "microsoft/unixcoder-base"
    # The task instruction put in front of every text embedded, index and checked code alike,
    # in the model's format (the embedding adapter's); empty for none. It changes every vector,
    # and the embedder's identity carries its hash (ADR-0040, decision 1)
    embedding_instruction: str = ""
    # A hosted embedding API with OpenAI's `/embeddings` shape (ADR-0034): its address, and the
    # environment variable holding its bearer key (empty for a server that takes none). An
    # empty address embeds locally, except for `VOYAGE_MODEL`, which names Voyage's API
    embedding_url: str = ""
    embedding_key_env: str = ""
    # A hosted model's limits (ADR-0040, decision 2), refused with a local model: the tokens one
    # text may have, in the embedder's identity (0: the hosted adapter's table of known models'
    # contexts), and the texts and tokens one request may carry (0: the adapter's defaults)
    embedding_max_tokens: int = 0
    embedding_batch_texts: int = 0
    embedding_batch_tokens: int = 0
    transform: TransformKind = TransformKind.WHITEN
    # Whitening keeps this many principal directions (fewer if the fit has fewer)
    whiten_dims: int = 256
    # Stage 4: search
    top_k: int = 10
    embedding_threshold: float = 0.0
    # Stage 5: suppression; cosine distance past which a stored embedding has drifted
    drift_threshold: float = 0.1
    # Stage 6: alignment
    alignment_enabled: bool = False
    alignment_tau: float = 0.5
    gap_open: float = 1.0
    gap_extend: float = 0.5
    # Stage 8: where the module map comes from (ADR-0038)
    module_map: ModuleMapMode = ModuleMapMode.FALLBACK
    # Pipeline: the time budget of one check, in seconds (N2)
    time_budget_s: float = 120.0
    # Sweep (ADR-0037), never read by the check; defaults from the sweep's step 1 (2026-11-29).
    # A copy group's members have at least this many named syntax nodes
    sweep_copy_nodes: int = 20
    # A near-copy pair is in each other's top `sweep_top_k` at cosine `sweep_near_cut` or more
    sweep_top_k: int = 10
    sweep_near_cut: float = 0.85

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ConfigError('version must not be empty; give it a name, such as "v6-local"')
        at_least_one = ("min_statements", "min_block_statements", "top_k", "whiten_dims")
        for name in (*at_least_one, "hash_max_pairs", "sweep_copy_nodes", "sweep_top_k"):
            if getattr(self, name) < 1:
                raise ConfigError(f"{name} is {getattr(self, name):g}; it must be 1 or more")
        for name, low, high in _RANGES:
            if not low <= getattr(self, name) <= high:
                raise ConfigError(
                    f"{name} is {getattr(self, name):g}; it must lie between {low:g} and {high:g}"
                )
        for name in ("gap_open", "gap_extend", "hash_min_nodes"):
            if getattr(self, name) < 0:
                raise ConfigError(f"{name} is {getattr(self, name):g}; it must be 0 or more")
        if self.time_budget_s <= 0:
            raise ConfigError(
                f"time_budget_s is {self.time_budget_s:g}; it must be more than 0 seconds"
            )
        if self.embedding_url and not self.embedding_url.startswith(("https://", "http://")):
            raise ConfigError("embedding_url must start with https:// or http://")
        if self.embedding_key_env and not self.embedding_url:
            raise ConfigError(
                "embedding_key_env is set but embedding_url is empty; set the service's address"
                " or leave embedding_key_env out"
            )
        limits = ("embedding_max_tokens", "embedding_batch_texts", "embedding_batch_tokens")
        for name in limits:
            if getattr(self, name) < 0:
                raise ConfigError(
                    f"{name} is {getattr(self, name)}; it must be 0 or more, or left out for"
                    " the default"
                )
            if getattr(self, name) and not self.hosted_embedder:
                raise ConfigError(
                    f"{name} is for a hosted embedding model; a local model"
                    f" {self.embedding_model} has its own limits, so leave it out"
                )
        if self.alignment_enabled and self.hosted_embedder:
            raise ConfigError(
                f"alignment_enabled needs a local embedding model, and {self.embedding_model}"
                " is a hosted one; set alignment_enabled = false"
            )
        if self.embedding_instruction and not self.embedding_instruction.strip():
            raise ConfigError("embedding_instruction must not be only whitespace; leave it empty")
        if self.embedding_instruction and self.hosted_embedder:
            raise ConfigError(
                "embedding_instruction is not built for a hosted"
                f" embedding_model {self.embedding_model}; leave it empty or use a local model"
            )
        if self.embedding_instruction and self.alignment_enabled:
            raise ConfigError(
                "embedding_instruction cannot be set with alignment_enabled = true: alignment"
                " reads the code without the instruction; leave embedding_instruction empty, or"
                " set alignment_enabled = false"
            )

    @property
    def hosted_embedder(self) -> bool:
        """True when the embedder is a hosted API (ADR-0034): `embedding_url` is set, or the
        model is `VOYAGE_MODEL`."""
        return bool(self.embedding_url) or self.embedding_model == VOYAGE_MODEL

    def statement_floor(self, level: Level) -> int:
        """The fewest statement nodes the F4 filter keeps at `level`: `min_statements` for a
        function, `min_block_statements` for a sub-block."""
        if level is Level.FUNCTION:
            return self.min_statements
        return self.min_block_statements

    def keeps_kind(self, unit: Unit) -> bool:
        """False for a callback's sub-block while `callback_blocks` is off: the parser emits
        them always, and stage 1 and the counts drop them by this."""
        return self.callback_blocks or not is_callback(unit)

    def dropped(self, unit: Unit) -> bool:
        """True when `unit` is dropped whatever its size: its file matches `exclude_globs`, or
        not `keeps_kind`."""
        return path_excluded(unit.file, self.exclude_globs) or not self.keeps_kind(unit)

    def is_noise(self, unit: Unit) -> bool:
        """True when the F4 filter drops `unit`: fewer statement nodes than its level's
        `statement_floor`, or `dropped`. Stage 2 and the sweep's scope both apply it."""
        return len(unit.statements) < self.statement_floor(unit.level) or self.dropped(unit)


def config_from_mapping(data: Mapping[str, object]) -> Config:
    """A `Config` from plain values, as a TOML file gives them (`cli.py`, experiment runners).

    Keys are `Config` field names; `version` is required and every other key is optional,
    falling back to its default. Lists become tuples, `representation`, `transform` and
    `module_map` take their enum values. `JUDGE_KEYS` are dropped unread (ADR-0035, decision
    11); the caller warns of them. An unknown key, a value of the wrong type or an unknown enum
    value raises `ConfigError`.
    """
    data = without_judge_keys(data)
    _refuse_unknown(data)
    if "version" not in data:
        raise ConfigError(
            "version is missing: set extends to the shipped config it builds on, or give it a"
            " version of its own"
        )
    values: dict[str, Any] = {}
    for name, raw in data.items():
        kind = _FIELD_KINDS[name]
        try:
            values[name] = _convert(raw, kind)
        except (TypeError, ValueError) as e:
            raise ConfigError(f"{name}: {e}") from e
    return Config(**values)


def without_judge_keys(data: Mapping[str, object]) -> dict[str, object]:
    """`data` without `JUDGE_KEYS`: what a config is read from (ADR-0035, decision 11)."""
    return {k: v for k, v in data.items() if k not in JUDGE_KEYS}


def _refuse_unknown(keys: Collection[str]) -> None:
    """`ConfigError` naming the keys that are not `Config` fields, with the near spelling of
    each, or every key accepted when none is near."""
    if not (unknown := sorted(set(keys) - _FIELD_KINDS.keys())):
        return
    near = {k: difflib.get_close_matches(k, _FIELD_KINDS, n=1) for k in unknown}
    if all(near.values()):
        hint = "; ".join(f"did you mean {near[k][0]} for {k}?" for k in unknown)
    else:
        hint = f"the keys accepted are {', '.join(_FIELD_KINDS)}"
    raise ConfigError(f"unknown config keys: {', '.join(unknown)}; {hint}")


# The keys a config that extends a shipped one may set with no `version` of its own
# (ADR-0039, decision 6): neither can make a stored index or transform wrong. `source_roots`
# sets modules and the sweep's scope, read after the build; the budget bounds a check's time.
# They still change what a run reports, so a run records them (`overrides_id`).
OVERRIDABLE_KEYS = ("source_roots", "time_budget_s")


def resolve_config(
    data: Mapping[str, object], shipped: Mapping[str, Config]
) -> tuple[Config, dict[str, object]]:
    """The config a file's `data` holds, and the overrides a run records under its version,
    given the configs the package ships by name (ADR-0039, decision 6). Without `extends`,
    `data` is a whole config with no overrides; a shipped config's version is refused unless
    the config equals that shipped config, else it would share that config's builds and
    transform. With `extends`, `data`'s other keys are set on the shipped config it
    names (`_extend`). `JUDGE_KEYS` are dropped first (`without_judge_keys`). `ConfigError`
    names the key and what is accepted."""
    data = without_judge_keys(data)
    if "extends" not in data:
        config = config_from_mapping(data)
        if config.version in shipped and config != shipped[config.version]:
            raise ConfigError(
                f"version: {config.version!r} is a shipped config's version, and this file's"
                f' values differ from it; set extends = "{config.version}" and only the keys'
                " that differ, or give the file a version of its own"
            )
        return config, {}
    name = data["extends"]
    if not isinstance(name, str) or name not in shipped:
        raise ConfigError(
            f"extends: {name!r} is not a shipped config's name; shipped: {', '.join(shipped)}"
        )
    rest = {k: v for k, v in data.items() if k != "extends"}
    return _extend(shipped[name], rest, shipped)


def _extend(
    base: Config, data: Mapping[str, object], shipped: Collection[str]
) -> tuple[Config, dict[str, object]]:
    """`base` with `data`'s values set, and the overrides a run records under `base`'s version:
    each key of `data` whose value differs from `base`'s, spelled as `config_to_mapping`
    spells it. With a `version` of its own, `data` may set any key, and there are no
    overrides; that version must not be one of `shipped`, the shipped configs' versions.
    Without one, `data` may set only `OVERRIDABLE_KEYS`."""
    before = config_to_mapping(base)
    config = config_from_mapping(before | dict(data))
    allowed = f"{', '.join(OVERRIDABLE_KEYS)} (and the [repository] table)"
    if "version" in data:
        if data["version"] in shipped:
            raise ConfigError(
                f"version: {data['version']!r} is a shipped config's version; give this file a"
                f' version of its own, such as "{base.version}-local", or leave version out and'
                f" set only {allowed}"
            )
        return config, {}
    if other := [k for k in data if k not in OVERRIDABLE_KEYS]:
        raise ConfigError(
            f"{', '.join(other)}: a key that changes how an index is made needs a version of"
            f' its own in this file (such as version = "{base.version}-local"); without one,'
            f" set only {allowed}"
        )
    after = config_to_mapping(config)
    return config, {k: after[k] for k in OVERRIDABLE_KEYS if k in data and after[k] != before[k]}


def overrides_id(overrides: Mapping[str, object]) -> str | None:
    """An id for a set of overrides (`resolve_config`) that a person can read and write in a
    config file, `source_roots = ["src"], time_budget_s = 60`: each key, by name, with its
    value as TOML and JSON both spell it, the same for the same keys and values in any order;
    None for none. Runs record the overrides, and `toki history` groups them by version and
    this id, and names a group by them. `JUDGE_KEYS` are left out, as a config read now drops
    them: a run saved before ADR-0027 may record one."""
    overrides = without_judge_keys(overrides)
    if not overrides:
        return None
    return ", ".join(f"{k} = {json.dumps(overrides[k], sort_keys=True)}" for k in sorted(overrides))


def config_to_mapping(config: Config) -> dict[str, object]:
    """Every `Config` field as plain values, the way a TOML file spells it (the full config,
    N4): the inverse of `config_from_mapping`. Enums become their values, tuples lists, and
    frozensets sorted lists."""

    def plain(v: object) -> object:
        if isinstance(v, Enum):
            return v.value
        if isinstance(v, frozenset):
            return sorted((plain(x) for x in v), key=str)
        if isinstance(v, tuple):
            return [plain(x) for x in v]
        return v

    return {f.name: plain(getattr(config, f.name)) for f in fields(config)}


def _kind_of(name: str, hint: object) -> object:
    """How a field's TOML value is read, from its type hint: a Python type, an enum, or a
    `(container, item)` pair for a homogeneous tuple or frozenset of one of those."""
    origin, args = get_origin(hint), get_args(hint)
    if isinstance(hint, type) and (hint in (str, int, float, bool) or issubclass(hint, StrEnum)):
        return hint
    if origin is tuple and len(args) == 2 and args[1] is Ellipsis:
        return (tuple, _kind_of(name, args[0]))
    if origin is frozenset and len(args) == 1:
        return (frozenset, _kind_of(name, args[0]))
    raise ConfigError(f"{name}: no TOML reading for a field of type {hint!r}")


# How each field's TOML value is read, derived from `Config`'s type hints.
_FIELD_KINDS: dict[str, object] = {
    name: _kind_of(name, hint) for name, hint in get_type_hints(Config).items()
}


def _convert(raw: object, kind: object) -> object:
    if isinstance(kind, tuple):
        container, item = kind
        if not isinstance(raw, list):
            raise TypeError(f"expected {_takes(kind)}, got {_given(raw)}")
        for x in raw:
            if not _fits(x, item):
                raise TypeError(f"expected {_takes(kind)}, got a list holding {_given(x)}")
        return container(_convert(x, item) for x in raw)
    if not _fits(raw, kind):
        raise TypeError(f"expected {_takes(kind)}, got {_given(raw)}")
    if kind is float:
        assert isinstance(raw, int | float)
        return float(raw)
    if isinstance(kind, type) and issubclass(kind, StrEnum):
        assert isinstance(raw, str)
        try:
            return kind(raw)
        except ValueError:
            raise ValueError(f"{raw!r} is not one of {', '.join(kind)}") from None
    return raw


def _fits(raw: object, kind: object) -> bool:
    """Whether a TOML value is of a field's kind. TOML writes 1 and 1.0 differently; both are
    a number here. A bool is not a number."""
    if isinstance(raw, bool):
        return kind is bool
    if kind is float:
        return isinstance(raw, int | float)
    if isinstance(kind, type) and issubclass(kind, StrEnum):
        return isinstance(raw, str)
    return isinstance(kind, type) and isinstance(raw, kind)


def _takes(kind: object) -> str:
    """What a field of `kind` takes, in a config file's words. A list's items are text, as
    every list field's are."""
    if isinstance(kind, tuple):
        return f"a list of {_takes(kind[1])}"
    if isinstance(kind, type) and issubclass(kind, StrEnum):
        return f"one of {', '.join(kind)}"
    words: dict[object, str] = {bool: "true or false", int: "a whole number", float: "a number"}
    return words.get(kind, "text")


def _given(raw: object) -> str:
    """A TOML value as a config file shows it: a number or true or false as it is, text in
    quotes, and the kind of anything else."""
    if isinstance(raw, bool):
        return str(raw).lower()
    if isinstance(raw, int | float):
        return str(raw)
    if isinstance(raw, str):
        return f'the text "{raw}"'
    if isinstance(raw, list):
        return "a list"
    return "a table" if isinstance(raw, dict) else "a date or time"
