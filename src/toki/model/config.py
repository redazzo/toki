"""The one versioned configuration (N4). Built by `cli.py`, passed to every stage."""

import difflib
import hashlib
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, fields
from enum import Enum, StrEnum
from typing import Any, get_args, get_origin, get_type_hints

from toki.model.errors import ConfigError
from toki.model.findings import ACTIONABLE_VERDICTS, Verdict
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


class JudgeBackend(StrEnum):
    """How stage 7 reaches the judge model: the Anthropic API, or the `claude` CLI on the
    user's subscription (D18)."""

    API = "api"
    CLI = "cli"


class ModuleMapMode(StrEnum):
    """Where stage 8's module map comes from (ADR-0012): the F14 fallback, or the target
    repository's declarations (`.toki/modules.toml`), falling back when they fail."""

    FALLBACK = "fallback"
    REPOSITORY = "repository"


# The one embedding model served by the Voyage API (public targets only, ADR-0005). It gives
# no node vectors, so alignment cannot run on it.
VOYAGE_MODEL = "voyage-code-3"

# The judge's effort levels, lowest first (stage 7).
JUDGE_EFFORTS = ("low", "medium", "high", "xhigh", "max")
# The judge prompt versions that tell a proven pair its proof (ADR-0017, decision 8). Hash
# proof needs one of them: no config version has hash pairs judged untold (decision 11).
PROOF_TELLING_PROMPTS = frozenset({"p4", "p5", "p6"})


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
    # Stages 2 and 4: hash proof (ADR-0017). Named nodes a statement run needs to be hashed and
    # paired by hash; 0 turns hash proof off
    hash_min_nodes: int = 0
    # Stage 4: hash pairs one diff function may get, largest run first (ADR-0017, decision 6)
    hash_max_pairs: int = 3
    # Stage 3: embedding
    embedding_model: str = "microsoft/unixcoder-base"
    # The task instruction put in front of every text embedded, index and checked code alike,
    # in the model's format (the embedding adapter's); empty for none. It changes every vector,
    # and the embedder's identity carries its hash (ADR-0022's amendment of 2026-12-08)
    embedding_instruction: str = ""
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
    alignment_threshold: float = 0.0
    # Stage 7: judge
    judge_backend: JudgeBackend = JudgeBackend.API
    judge_model: str = "claude-sonnet-5-5"
    # Must equal the judge adapter's `prompt_version`; stage 7 checks it (N4)
    prompt_version: str = "p1"
    # How hard the judge thinks: one of JUDGE_EFFORTS (the API's effort levels)
    judge_effort: str = "medium"
    # Stage 8: verdicts the delivery rule lets through; none in phase 0 (report-only)
    enabled_verdicts: frozenset[Verdict] = frozenset()
    # Stage 8: where scope's module map comes from (ADR-0012)
    module_map: ModuleMapMode = ModuleMapMode.FALLBACK
    # Pipeline: the time budget of one check, in seconds (N2)
    time_budget_s: float = 120.0
    # Families stage (ADR-0025), read after the judge; it changes no index and no verdict.
    # Groups of path prefixes that mirror each other (`model.mirror_paths`); none by default
    mirror_roots: tuple[tuple[str, ...], ...] = ()
    # Co-change (B6, measured by stage 4): commits a candidate must share with a unit, the
    # files past which a commit is bulk and counts for nothing, and the candidates a unit's
    # line histories are read for
    cochange_min_commits: int = 2
    cochange_bulk_files: int = 30
    cochange_max_candidates: int = 20
    # Sweep (ADR-0015), never read by the check; defaults from the sweep's step 1 (2026-11-29).
    # A copy group's members have at least this many named syntax nodes
    sweep_copy_nodes: int = 20
    # A near-copy pair is in each other's top `sweep_top_k` at cosine `sweep_near_cut` or more
    sweep_top_k: int = 10
    sweep_near_cut: float = 0.85
    # Judge calls one sweep may make; whole groups only
    sweep_judge_budget: int = 300

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ConfigError("version must not be empty")
        at_least_one = (
            "min_statements",
            "min_block_statements",
            "top_k",
            "whiten_dims",
            "cochange_min_commits",
            "cochange_bulk_files",
        )
        for name in (*at_least_one, "hash_max_pairs", "sweep_copy_nodes", "sweep_top_k"):
            if getattr(self, name) < 1:
                raise ConfigError(f"{name} must be at least 1")
        if not -1.0 <= self.alignment_tau <= 1.0:
            raise ConfigError("alignment_tau must lie in [-1, 1]")
        if self.gap_open < 0 or self.gap_extend < 0:
            raise ConfigError("gap penalties must not be negative")
        if not 0.0 <= self.drift_threshold <= 2.0:
            raise ConfigError("drift_threshold must lie in [0, 2]")
        if self.time_budget_s <= 0:
            raise ConfigError("time_budget_s must be positive")
        if not -1.0 <= self.sweep_near_cut <= 1.0:
            raise ConfigError("sweep_near_cut must lie in [-1, 1]")
        if self.hash_min_nodes < 0:
            raise ConfigError("hash_min_nodes must not be negative")
        if self.hash_min_nodes and self.prompt_version not in PROOF_TELLING_PROMPTS:
            telling = ", ".join(sorted(PROOF_TELLING_PROMPTS))
            raise ConfigError(f"hash proof (hash_min_nodes above 0) needs prompt_version {telling}")
        if self.sweep_judge_budget < 0:
            raise ConfigError("sweep_judge_budget must not be negative")
        if self.cochange_max_candidates < 0:
            raise ConfigError("cochange_max_candidates must not be negative")
        for group in self.mirror_roots:
            roots = [r.strip("/") for r in group]
            if len(roots) < 2 or not all(roots) or len(set(roots)) < len(roots):
                raise ConfigError(
                    f"mirror_roots: each group needs two or more different, non-empty roots;"
                    f" got {list(group)}"
                )
        if self.alignment_enabled and self.embedding_model == VOYAGE_MODEL:
            raise ConfigError(f"{VOYAGE_MODEL} gives no node vectors; turn alignment off")
        if self.embedding_instruction and not self.embedding_instruction.strip():
            raise ConfigError("embedding_instruction must not be only whitespace; leave it empty")
        if self.embedding_instruction and self.embedding_model == VOYAGE_MODEL:
            raise ConfigError(
                f"embedding_instruction is not built for embedding_model {VOYAGE_MODEL};"
                " leave it empty or use a local model"
            )
        if self.embedding_instruction and self.alignment_enabled:
            raise ConfigError(
                "embedding_instruction cannot be set with alignment_enabled: node vectors are"
                " made from the bare text; leave one of them out"
            )
        if self.judge_effort not in JUDGE_EFFORTS:
            raise ConfigError(f"judge_effort must be one of {', '.join(JUDGE_EFFORTS)}")
        if not self.enabled_verdicts <= ACTIONABLE_VERDICTS:
            raise ConfigError("enabled_verdicts may hold only actionable verdicts")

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

    @property
    def verdict_cache_version(self) -> str:
        """What the verdict cache keys on beside `Pair.verdict_key` (N4): `version` and the
        judge's identity, so a judge setting changed under one `version` misses the cache
        instead of reusing verdicts another judge gave. `alignment_enabled` is in it because
        it decides whether the judge is asked for ranges (stage 7)."""
        ranges = "aligned" if self.alignment_enabled else "judge-ranges"
        judge = [self.prompt_version, self.judge_backend.value, self.judge_model, self.judge_effort]
        return json.dumps([self.version, *judge, ranges])  # no field's text can fake a split


def config_from_mapping(data: Mapping[str, object]) -> Config:
    """A `Config` from plain values, as a TOML file gives them (`cli.py`, experiment runners).

    Keys are `Config` field names; `version` is required and every other key is optional,
    falling back to its default. Lists become tuples, `representation`, `transform`,
    `judge_backend` and `module_map` take their enum values, `enabled_verdicts` a list of
    verdict names. An unknown key, a value of the wrong type or an unknown enum value raises
    `ConfigError`.
    """
    _refuse_unknown(data)
    if "version" not in data:
        raise ConfigError("version is required")
    values: dict[str, Any] = {}
    for name, raw in data.items():
        kind = _FIELD_KINDS[name]
        try:
            values[name] = _convert(raw, kind)
        except (TypeError, ValueError) as e:
            raise ConfigError(f"{name}: {e}") from e
    return Config(**values)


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
# (ADR-0021, decision 8): none of them can make a stored index, transform or cached verdict
# wrong. `source_roots` sets modules and the sweep's scope, read after the build;
# `judge_backend` is in `verdict_cache_version`, so a changed one misses the cache; the two
# budgets bound a check's time and a sweep's judge calls; `mirror_roots` is read only by the
# families stage, after the judge (ADR-0025). They still change what a run reports, so a run
# records them (`overrides_id`).
OVERRIDABLE_KEYS = (
    "source_roots",
    "judge_backend",
    "time_budget_s",
    "sweep_judge_budget",
    "mirror_roots",
)


def resolve_config(
    data: Mapping[str, object], shipped: Mapping[str, Config]
) -> tuple[Config, dict[str, object]]:
    """The config a file's `data` holds, and the overrides a run records under its version,
    given the configs the package ships by name (ADR-0021, decision 8). Without `extends`,
    `data` is a whole config with no overrides; a shipped config's version is refused unless
    the config equals that shipped config, else it would share that config's builds, transform
    and cached verdicts. With `extends`, `data`'s other keys are set on the shipped config it
    names (`_extend`). `ConfigError` names the key and what is accepted."""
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
    allowed = ", ".join(OVERRIDABLE_KEYS)
    if "version" in data:
        if data["version"] in shipped:
            raise ConfigError(
                f"version: {data['version']!r} is a shipped config's version; give this file a"
                f" version of its own, such as '{base.version}-local', or leave version out and"
                f" set only {allowed}"
            )
        return config, {}
    if other := [k for k in data if k not in OVERRIDABLE_KEYS]:
        raise ConfigError(
            f"{', '.join(other)}: a key that can change a stored index or verdict needs a"
            f" version of its own in this file (such as version = '{base.version}-local');"
            f" without one, set only {allowed}"
        )
    after = config_to_mapping(config)
    return config, {k: after[k] for k in OVERRIDABLE_KEYS if k in data and after[k] != before[k]}


def overrides_id(overrides: Mapping[str, object]) -> str | None:
    """A short id for a set of overrides (`resolve_config`), the same for the same keys and
    values in any order; None for none. Runs record the overrides, and `toki history` groups
    them by version and this id."""
    if not overrides:
        return None
    text = json.dumps(dict(overrides), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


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
            raise TypeError(f"expected a list, got {type(raw).__name__}")
        return container(_convert(x, item) for x in raw)
    if kind is float:
        # TOML writes 1 and 1.0 differently; both are a float here. A bool is not.
        if isinstance(raw, bool) or not isinstance(raw, int | float):
            raise TypeError(f"expected a number, got {type(raw).__name__}")
        return float(raw)
    if kind is int and isinstance(raw, bool):
        raise TypeError("expected an integer, got bool")
    if isinstance(kind, type) and issubclass(kind, StrEnum):
        if not isinstance(raw, str):
            raise TypeError(f"expected a string, got {type(raw).__name__}")
        try:
            return kind(raw)
        except ValueError:
            raise ValueError(f"{raw!r} is not one of {', '.join(kind)}") from None
    assert isinstance(kind, type)
    if not isinstance(raw, kind):
        raise TypeError(f"expected {kind.__name__}, got {type(raw).__name__}")
    return raw
